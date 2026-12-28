"""Economics, fairness, exports, audit chain and message previews."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from urjasetu.lab.audit import GENESIS, chain, head, verify
from urjasetu.lab.economics import crf, cycle_life, evaluate, price_by_block
from urjasetu.lab.fairness import gini, jain
from urjasetu.lab.ledger import build_ledger
from urjasetu.lab.messages import previews, sms_segments
from urjasetu.lab.report import CSV_TABLES, csv_table, safe_run_dir, validate_bundle, write_bundle
from urjasetu.lab.runner import result_hash


def test_price_profile_and_finance_helpers(cfg) -> None:  # type: ignore[no-untyped-def]
    p = price_by_block(cfg.economics)
    assert p.shape == (96,) and p[80] == 10.0 and p[40] == 2.0 and p[0] == 8.0
    assert abs(crf(0.10, 5) - 0.263797) < 1e-5
    assert cycle_life(0.2, [(0.2, 5000), (0.8, 1200)], 1.0) == 5000
    assert cycle_life(0.5, [(0.2, 5000), (0.8, 1200)], 0.5) == pytest.approx(1550.0)


def test_transfers_do_not_change_resource_value(cfg, world, runs) -> None:  # type: ignore[no-untyped-def]
    b, u = runs
    led = build_ledger(cfg, world, b, u)
    e0 = evaluate(cfg, world, b, u, led)
    rich = cfg.economics.model_copy(update={"credit_inr_per_event": 500.0, "dfpo_inr_per_kw_year": 1e6})
    e1 = evaluate(cfg, world, b, u, led, rich)
    assert e1["perspectives"]["resource_trc_like"] == pytest.approx(e0["perspectives"]["resource_trc_like"])
    assert e1["perspectives"]["participant"] > e0["perspectives"]["participant"]
    dfpo_line = next(ln for ln in e1["lines"] if ln["basis"] == "CAPACITY_MW_YEAR")
    assert dfpo_line["perspectives"] == ["discom"] and dfpo_line["kind"] == "transfer"


def test_participants_pay_for_refill_losses_like_the_real_data_settlement(cfg, world, runs) -> None:  # type: ignore[no-untyped-def]
    b, u = runs
    led = build_ledger(cfg, world, b, u)
    e = evaluate(cfg, world, b, u, led)
    line = next(ln for ln in e["lines"] if ln["stream"].startswith("Extra electricity participants buy"))
    assert line["perspectives"] == ["participant"] and line["inr_per_year"] <= 0
    credits = next(ln for ln in e["lines"] if ln["stream"] == "Participant credits")["inr_per_year"]
    wear = next(ln for ln in e["lines"] if ln["stream"].startswith("Battery wear"))["inr_per_year"]
    assert e["perspectives"]["participant"] == pytest.approx(credits + line["inr_per_year"] + wear)
    free = cfg.economics.model_copy(update={"retail_tariff_inr_per_kwh": 0.0})
    assert evaluate(cfg, world, b, u, led, free)["perspectives"]["participant"] >= e["perspectives"]["participant"]
    # Same rule as settlement.py: delivered x (1 / round trip - 1) x tariff, from each home's own efficiencies.
    pop = world.pop
    expected = sum(o["delivered_kwh"] * (1 / (pop.eta_inv[o["h"]] * pop.eta_chg[o["h"]]) - 1)
                   for o in u.outcomes if o["delivered_kwh"] > 1e-9) * cfg.economics.retail_tariff_inr_per_kwh
    assert -line["inr_per_year"] == pytest.approx(expected * cfg.economics.stress_days_per_year / cfg.season_days)


def test_break_even_capex_multiplier_is_consistent(cfg, world, runs) -> None:  # type: ignore[no-untyped-def]
    b, u = runs
    led = build_ledger(cfg, world, b, u)
    e = evaluate(cfg, world, b, u, led)
    m = e["break_even"]["capex_multiplier_for_resource_zero"]
    if m is None or m <= 0:
        pytest.skip("no positive break-even capex in this fixture (programme uneconomic at any capex)")
    scaled = cfg.economics.model_copy(update={"capex_inr": {k: v * m for k, v in cfg.economics.capex_inr.items()}})
    assert evaluate(cfg, world, b, u, led, scaled)["perspectives"]["resource_trc_like"] == pytest.approx(0.0, abs=1e-6)


def test_jain_and_gini() -> None:
    assert jain(np.ones(5)) == pytest.approx(1.0)
    assert jain(np.array([1, 0, 0, 0])) == pytest.approx(0.25)
    assert gini(np.ones(4)) == pytest.approx(0.0)
    assert np.isnan(jain(np.zeros(3)))


def test_fairness_report_fields(bundle) -> None:  # type: ignore[no-untyped-def]
    f = bundle["fairness"]
    assert 0 < f["jain_events_called"] <= 1
    assert {"segment_LOW", "battery_small", "mechanism_EP1"} <= set(f["groups"])


def test_exports_round_trip(bundle, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    d = write_bundle(bundle, tmp_path)
    for name in CSV_TABLES:
        text = (d / f"{name}.csv").read_text()
        assert text.startswith("# SIMULATION"), name
        assert len(text.splitlines()) > 2, name
    data = json.loads((d / "bundle.json").read_text())
    assert validate_bundle(data) == (True, "ok")
    tampered = copy.deepcopy(data)
    tampered["summary"]["delivered_kwh"] = 1e9
    ok, msg = validate_bundle(tampered)
    assert not ok and "mismatch" in msg
    assert "SIMULATION" in (d / "report.html").read_text()


def test_csv_has_no_personal_data(bundle) -> None:  # type: ignore[no-untyped-def]
    import re
    text = "".join(csv_table(bundle, n) for n in CSV_TABLES)
    assert not re.search(r"\b[6-9]\d{9}\b", text), "phone-number-like pattern in export"
    assert not re.search(r"[\w.]+@[\w.]+\.\w+", text), "email-like pattern in export"


@pytest.mark.parametrize("rid", ["../x", "run_123", "run_../../etc", "run_ABCDEF0123456789"])
def test_safe_run_dir_rejects_bad_ids(rid: str, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        safe_run_dir(tmp_path, rid)


def test_audit_chain_detects_tampering() -> None:
    c = chain([{"type": "PLAN", "n": i} for i in range(5)])
    assert verify(c) == (True, None)
    bad = copy.deepcopy(c)
    bad[2]["n"] = 99
    assert verify(bad) == (False, 2)
    assert verify(c[:2] + c[3:])[0] is False


def test_sms_segmenting_and_previews() -> None:
    assert sms_segments("hello")["encoding"] == "GSM-7"
    assert sms_segments("नमस्ते")["encoding"] == "UCS-2"
    assert sms_segments("a" * 161)["segments"] == 2
    msgs = previews(0, 72, 80, 2.0, 0.3, 11.5)
    assert all(m["mock"] for m in msgs)
    assert {m["lang"] for m in msgs} == {"en", "hi"}
    assert any("switch" in m["text"].lower() for m in msgs if m["lang"] == "en")


def test_audit_chain_detects_reordering_deletion_insertion_and_malformed_entries() -> None:
    c = chain([{"type": "PLAN", "n": i} for i in range(6)])
    assert verify(c, expected_head=head(c), expected_count=6) == (True, None)
    assert verify([c[0], c[2], c[1], *c[3:]])[0] is False  # reordered
    assert verify(c[:3] + c[4:])[0] is False  # deleted from the middle
    forged = {**c[2], "n": 99}
    assert verify([*c[:3], forged, *c[3:]])[0] is False  # inserted
    assert verify([*c[:2], "not an entry", *c[3:]]) == (False, 2)  # malformed
    assert verify([*c[:2], {k: v for k, v in c[2].items() if k != "hash"}, *c[3:]]) == (False, 2)


def test_truncated_tail_is_caught_only_with_the_recorded_head() -> None:
    c = chain([{"type": "PLAN", "n": i} for i in range(5)])
    assert verify(c[:3]) == (True, None)  # a bare chain cannot see a missing tail...
    assert verify(c[:3], expected_head=head(c)) == (False, 3)  # ...the recorded head can
    assert verify(c[:3], expected_count=5) == (False, 3)
    assert head([]) == GENESIS


def test_exported_bundle_reverifies_after_import_and_detects_a_cut_trail(bundle) -> None:  # type: ignore[no-untyped-def]
    import json as _json

    data = _json.loads(_json.dumps(bundle))  # export, then import
    assert validate_bundle(data) == (True, "ok")
    cut = copy.deepcopy(data)
    cut["audit"]["entries"] = cut["audit"]["entries"][:-1]
    cut["meta"]["result_hash"] = result_hash(cut)  # even with the result hash recomputed by the editor
    ok, msg = validate_bundle(cut)
    assert not ok and "audit trail broken" in msg
