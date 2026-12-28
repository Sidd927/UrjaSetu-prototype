"""The published experiment files, the register and the engine in this commit have to agree with each other."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from urjasetu.vpp import benchmark as bm

DOCS = Path(__file__).resolve().parents[2] / "docs" / "vpp"


def published(name: str) -> dict[str, Any]:
    return json.loads((DOCS / "results" / name).read_text(encoding="utf-8"))


def test_every_result_was_made_by_the_engine_in_this_commit():
    files = ["confirmatory", "development", "sensitivity", "conditions"]
    prints = {published(f"benchmark_{f}.json")["provenance"]["code_fingerprint"] for f in files}
    prints |= {published(f)["code_fingerprint"] for f in ("demo_context.json", "backup_losses.json")}
    assert prints == {bm.code_fingerprint()}
    assert bm.code_fingerprint() in (DOCS / "EXPERIMENT_REGISTER.md").read_text(encoding="utf-8")


def test_the_register_reports_every_one_time_verdict_as_published():
    b = published("benchmark_confirmatory.json")
    assert b["purpose"] == "confirmatory" and b["provenance"]["seeds"] == [986001, 986040, 40]
    section = (DOCS / "EXPERIMENT_REGISTER.md").read_text(encoding="utf-8").split("## 9. Result")[1]
    told = dict(re.findall(r"^\| (H\d+[bc]?) \| (Held|\*\*Did not hold\*\*) \|", section, flags=re.M))
    assert told == {v["id"]: "Held" if v["result"] == "PASS" else "**Did not hold**" for v in b["verdicts"]}


def test_the_pass_marks_were_not_moved_between_the_runs():
    a, b = published("benchmark_development.json"), published("benchmark_confirmatory.json")
    assert [(v["id"], v["claim"], v["rule"]) for v in a["verdicts"]] == [
        (v["id"], v["claim"], v["rule"]) for v in b["verdicts"]
    ]


@pytest.mark.parametrize("condition", ["faults", "shedding"])
def test_the_listed_backup_losses_add_up_to_the_published_loss(condition: str):
    x = published("backup_losses.json")
    total = sum(r["home_hours_lost"] for r in x["losses"] if r["condition"] == condition)
    arm = published("benchmark_confirmatory.json")["summary"][condition][bm.PRODUCT]
    assert total == pytest.approx(arm["harm_home_hours"])
    # The site says that homes which had run an event lost backup only in cuts of nearly four hours or more.
    assert x["summary"][condition]["shortest_cut_hours_for_them"] >= 3.75
    assert x["summary"]["faults"]["homes"] == 4  # quoted on the About page


@pytest.mark.parametrize("which", [[], ["--product"]], ids=["engine vpp-1.0 as frozen", "product vpp-1.1"])
def test_the_demonstration_still_matches_its_manifest(which: list[str]):
    script = DOCS.parents[1] / "scripts" / "vpp_demo_manifest.py"
    r = subprocess.run([sys.executable, str(script), *which], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_product_manifest_agrees_with_the_published_evenings():
    """Two scripts, two files, one product."""
    m, e = published("demo_manifest_vpp-1.1.json"), published("demo_evenings.json")
    assert (
        m["code_fingerprint"]
        == e["versions"]["engine_fingerprint"]
        == published("demo_manifest.json")["code_fingerprint"]
    )
    for name in ("typical", "favourable", "adverse"):
        a, b = m["evenings"][name], e["chosen"][name]["row"]
        assert a["seed"] == b["seed"]
        assert a["result"]["delivered_kwh"] == pytest.approx(b["delivered_kwh"], rel=1e-4)
        assert a["net_inr"]["combined"] == pytest.approx(b["combined_net_inr"], abs=0.005)
        assert a["net_inr"]["operator"] + a["net_inr"]["households"] == pytest.approx(
            a["net_inr"]["combined"], abs=0.001
        )
