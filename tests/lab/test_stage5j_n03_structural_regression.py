"""Stage 5J N-03: the two-tier legacy regression checker (scripts/check_legacy_regression.py).

Every test runs the real ``main()`` on a mutated copy of the published reference, in BOTH platform modes (the
reference-platform status is monkeypatched), so each one shows what happens on the reference Mac (STRICT) and on any
other platform (REPORT-ONLY). Structural faults must fail in both; value differences only in STRICT.
"""

from __future__ import annotations

import copy
import json
import math
import runpy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from urjasetu.lab import provenance as pv
from urjasetu.lab import safe_io as sio

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_legacy_regression.py"
BENCH = REPO / "docs" / "results" / "benchmark.json"
MODES = [pytest.param(True, id="STRICT-reference-platform"), pytest.param(False, id="REPORT-ONLY-other-platform")]
P = "normal"  # the preset most mutations touch


@pytest.fixture(scope="module")
def mod() -> dict[str, Any]:
    return runpy.run_path(str(SCRIPT), run_name="not_main")


@pytest.fixture(scope="module")
def reference() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(BENCH.read_text())
    return data


def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mod: dict[str, Any], cand: dict[str, Any] | bytes | None,
        is_reference: bool) -> tuple[int, dict[str, Any]]:
    """Run main() on ``cand`` (a dict is written as JSON, bytes verbatim, None = no file); return (exit, report)."""
    root = tmp_path / "runs"
    monkeypatch.setattr(sio, "DEFAULT_RUNS_ROOT", root)
    monkeypatch.setattr(pv, "reference_platform_status", lambda: {"is_reference": is_reference, "mismatches": {}})
    path = tmp_path / f"cand-{len(list(tmp_path.glob('cand-*')))}.json"
    if isinstance(cand, dict):
        path.write_text(json.dumps(cand, indent=1))
    elif isinstance(cand, bytes):
        path.write_bytes(cand)
    before = set(root.glob("regression/*")) if root.exists() else set()
    code = int(mod["main"]([str(path)]))
    (new,) = set(root.glob("regression/*")) - before
    report: dict[str, Any] = json.loads((new / "legacy_regression.json").read_text())
    assert report["mode"] == ("STRICT" if is_reference else "REPORT-ONLY")
    return code, report


def mutated(reference: dict[str, Any], f: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    c = copy.deepcopy(reference)
    f(c)
    return c


def row(c: dict[str, Any], i: int = 0) -> dict[str, Any]:
    r: dict[str, Any] = c["presets"][P]["rows"][i]
    return r


def with_extensions(c: dict[str, Any]) -> None:
    """Approved extensions as the current harness writes them: new metrics in rows and stats, safety_uncertainty."""
    for pr in c["presets"].values():
        for i, r in enumerate(pr["rows"]):
            r.update({"m_grp_P_cihh_avoided": 0.5 * i, "pc_EP1_LA_events_ppa": float(i), "s01_violations": 0.0,
                      "s04b_shortfall_kwh": None, "outage_shortened_events": 1.0, "outage_superseded_events": 0.0,
                      "overrun_ended_by_outage_events": 2.0})
        for k in ("m_grp_P_cihh_avoided", "pc_EP1_LA_events_ppa", "s01_violations", "outage_superseded_events"):
            pr["stats"][k] = {**pr["stats"]["delivered_kwh"], "ci95_mean": [0.0, 1.0]}
        pr["safety_uncertainty"] = {"rate": "per 1000 events", "caveats": ["SIMULATED"],
                                    "strata": {"EP1_LA": {"numerator": 2.0, "denominator": 40.0, "ci95_note": None,
                                                          "design_effect": {"icc": None, "icc_estimable": False}}}}


# ============================================================================== baselines

@pytest.mark.parametrize("is_reference", MODES)
def test_the_reference_itself_is_exact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mod: dict[str, Any],
                                       reference: dict[str, Any], is_reference: bool) -> None:
    code, rep = run(tmp_path, monkeypatch, mod, reference, is_reference)
    assert code == 0 and rep["exact"] and rep["structural_faults"] == 0 and rep["differences"] == 0
    assert rep["values_checked"] == 21 * (10 * 22 + 21 * 10 + 3)   # rows (verdict + 21), stats, verdict counts
    assert rep["tolerance"] == {"absolute": 0.0, "relative": 0.0}


@pytest.mark.parametrize("is_reference", MODES)
def test_approved_extensions_pass_in_every_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mod: dict[str, Any],
                                                reference: dict[str, Any], is_reference: bool) -> None:
    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, with_extensions), is_reference)
    assert code == 0 and rep["exact"], rep["structural"]
    assert rep["extension_values_checked"] > 0


def test_approved_extension_pattern_never_matches_a_historical_key(mod: dict[str, Any]) -> None:
    pat = mod["APPROVED_ROW_EXTENSIONS"]
    assert not [k for k in (*mod["LEGACY_ROW_KEYS"], "seed", "verdict") if pat.match(k)]
    assert pat.match("s04b_shortfall_kwh") and pat.match("m_grp_INP_cihh_avoided_home_q90")
    assert not pat.match("delivered_kwh_v2") and not pat.match("x_m_foo") and not pat.match("s10_foo")


# ============================================================================== historical metric removed

REMOVALS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "row legacy key": lambda c: row(c).pop("delivered_kwh"),
    "row legacy key in a later row": lambda c: row(c, 7).pop("reserve_breaches"),
    "row verdict": lambda c: row(c).pop("verdict"),
    "row seed": lambda c: row(c).pop("seed"),
    "legacy statistics": lambda c: c["presets"][P]["stats"].pop("avoided_dt_trips"),
    "one statistic field": lambda c: c["presets"][P]["stats"]["delivered_kwh"].pop("p90"),
    "a whole preset": lambda c: c["presets"].pop(P),
    "a row": lambda c: c["presets"][P]["rows"].pop(),
    "rows section": lambda c: c["presets"][P].pop("rows"),
    "stats section": lambda c: c["presets"][P].pop("stats"),
    "verdicts section": lambda c: c["presets"][P].pop("verdicts"),
    "seeds section": lambda c: c["presets"][P].pop("seeds"),
    "description": lambda c: c["presets"][P].pop("description"),
    "all presets": lambda c: c.__setitem__("presets", {}),
    "presets key": lambda c: c.pop("presets"),
    "seeds_per_preset": lambda c: c.pop("seeds_per_preset"),
    "base_seed": lambda c: c.pop("base_seed"),
    "note": lambda c: c.pop("note"),
    "legacy key renamed into an approved namespace": lambda c: [
        r.__setitem__("m_delivered_kwh", r.pop("delivered_kwh")) for r in c["presets"][P]["rows"]],
}


@pytest.mark.parametrize("is_reference", MODES)
@pytest.mark.parametrize("what", list(REMOVALS))
def test_a_removed_historical_metric_fails_in_every_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                         mod: dict[str, Any], reference: dict[str, Any],
                                                         is_reference: bool, what: str) -> None:
    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, REMOVALS[what]), is_reference)
    assert code == 1 and rep["structural_faults"] >= 1 and not rep["exact"]


def test_removal_diagnostics_name_the_place(mod: dict[str, Any], reference: dict[str, Any]) -> None:
    res = mod["compare"](reference, mutated(reference, lambda c: row(c, 3).pop("failed_kwh")))
    (f,) = res["structural"]
    assert f == {"what": "missing historical row key", "preset": P, "row": 3, "seed": row(reference, 3)["seed"],
                 "key": "failed_kwh"}


# ============================================================================== historical value changed

VALUE_CHANGES: dict[str, tuple[Callable[[dict[str, Any]], Any], str]] = {
    "row float": (lambda c: row(c).__setitem__("delivered_kwh", row(c)["delivered_kwh"] + 0.001), "delivered_kwh"),
    "row integer count": (lambda c: row(c).__setitem__("home_events_called", row(c)["home_events_called"] + 1),
                          "home_events_called"),
    "statistic": (lambda c: c["presets"][P]["stats"]["delivered_kwh"].__setitem__("p50", 1.0),
                  "stats.delivered_kwh.p50"),
    "ci95 bound": (lambda c: c["presets"][P]["stats"]["failed_kwh"]["ci95_mean"].__setitem__(1, 99.0),
                   "stats.failed_kwh.ci95_mean"),
}


def _flip_verdict(c: dict[str, Any]) -> None:
    """Change one row's verdict and keep the counts consistent with the rows (a genuine value change, not a fault)."""
    r = row(c)
    new = next(v for v in ("NET BENEFIT", "NET HARM", "NO MATERIAL CHANGE") if v != r["verdict"])
    counts = c["presets"][P]["verdicts"]
    counts[r["verdict"]] -= 1
    counts[new] = counts.get(new, 0) + 1
    r["verdict"] = new


VALUE_CHANGES["row verdict and counts"] = (_flip_verdict, "verdict")


@pytest.mark.parametrize("is_reference", MODES)
@pytest.mark.parametrize("what", list(VALUE_CHANGES))
def test_a_changed_value_fails_strict_and_is_reported_elsewhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                mod: dict[str, Any], reference: dict[str, Any],
                                                                is_reference: bool, what: str) -> None:
    f, key = VALUE_CHANGES[what]
    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, f), is_reference)
    assert rep["structural_faults"] == 0, rep["structural"]
    assert rep["differences"] >= 1 and key in rep["differences_by_key"]
    assert code == (1 if is_reference else 0)


def test_value_diagnostics_give_count_and_max_differences(mod: dict[str, Any], reference: dict[str, Any]) -> None:
    def bump(c: dict[str, Any]) -> None:
        for i, d in ((0, 0.5), (4, 2.0)):
            row(c, i)["delivered_kwh"] += d

    res = mod["compare"](reference, mutated(reference, bump))
    s = res["differences_by_key"]["delivered_kwh"]
    assert s["differences"] == 2 and s["max_abs_diff"] == pytest.approx(2.0)
    a = row(reference, 4)["delivered_kwh"]
    assert s["max_rel_diff"] == pytest.approx(max(0.5 / (row(reference)["delivered_kwh"] + 0.5), 2.0 / (a + 2.0)))
    json.dumps(res, allow_nan=False)   # the report is valid JSON (no Infinity even for a change from zero)


@pytest.mark.parametrize("is_reference", MODES)
def test_a_whole_platform_shift_is_report_only_off_the_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                 mod: dict[str, Any], reference: dict[str, Any],
                                                                 is_reference: bool) -> None:
    """What a Linux benchmark looks like: every legacy float moves a little, the structure is untouched."""
    def shift(c: dict[str, Any]) -> None:
        for pr in c["presets"].values():
            for r in pr["rows"]:
                for k, v in r.items():
                    if isinstance(v, float):
                        r[k] = round(v + 0.001, 3)

    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, shift), is_reference)
    assert rep["structural_faults"] == 0 and rep["differences"] > 1000
    assert code == (1 if is_reference else 0)


# ============================================================================== experimental design changed (N-03)

DESIGN_CHANGES: dict[str, Callable[[dict[str, Any]], Any]] = {
    "seed list": lambda c: c["presets"][P]["seeds"].__setitem__(0, 1),
    "seed list order": lambda c: c["presets"][P]["seeds"].reverse(),
    "description": lambda c: c["presets"][P].__setitem__("description", "changed"),
    "row seed": lambda c: row(c).__setitem__("seed", 1),
    "row order": lambda c: c["presets"][P]["rows"].reverse(),
    "seeds_per_preset": lambda c: c.__setitem__("seeds_per_preset", 5),
    "base_seed": lambda c: c.__setitem__("base_seed", 7),
}


@pytest.mark.parametrize("is_reference", MODES)
@pytest.mark.parametrize("what", list(DESIGN_CHANGES))
def test_a_changed_experimental_design_fails_in_every_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                           mod: dict[str, Any], reference: dict[str, Any],
                                                           is_reference: bool, what: str) -> None:
    """The N-03 finding: before Stage 5J a changed seed list or description was a REPORT-ONLY value difference."""
    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, DESIGN_CHANGES[what]), is_reference)
    assert code == 1 and rep["structural_faults"] >= 1


# ============================================================================== changed type or schema

SCHEMA_CHANGES: dict[str, Callable[[dict[str, Any]], Any]] = {
    "integer count becomes float": lambda c: row(c).__setitem__("avoided_dt_trips", float(row(c)["avoided_dt_trips"])),
    "float becomes string": lambda c: row(c).__setitem__("delivered_kwh", str(row(c)["delivered_kwh"])),
    "float becomes bool": lambda c: row(c).__setitem__("curtailed_kwh", True),
    "float becomes null": lambda c: row(c).__setitem__("failed_kwh", None),
    "integer becomes bool": lambda c: row(c).__setitem__("reserve_breaches", False),
    "seed becomes string": lambda c: row(c).__setitem__("seed", str(row(c)["seed"])),
    "ci95 becomes a number": lambda c: c["presets"][P]["stats"]["delivered_kwh"].__setitem__("ci95_mean", 1.0),
    "ci95 loses a bound": lambda c: c["presets"][P]["stats"]["delivered_kwh"]["ci95_mean"].pop(),
    "statistic becomes string": lambda c: c["presets"][P]["stats"]["delivered_kwh"].__setitem__("mean", "1.0"),
    "row becomes a list": lambda c: c["presets"][P]["rows"].__setitem__(0, list(row(c).values())),
    "rows becomes an object": lambda c: c["presets"][P].__setitem__("rows", {"0": row(c)}),
    "stats becomes a list": lambda c: c["presets"][P].__setitem__("stats", []),
    "preset becomes a list": lambda c: c["presets"].__setitem__(P, []),
    "verdict outside the vocabulary": lambda c: row(c).__setitem__("verdict", "NET BENEFIT?"),
    "verdict count key outside the vocabulary": lambda c: c["presets"][P]["verdicts"].__setitem__("MAYBE", 0),
    "verdict count negative": lambda c: c["presets"][P]["verdicts"].__setitem__("NET HARM", -1),
    "verdict count float": lambda c: c["presets"][P]["verdicts"].__setitem__(
        "NET HARM", float(c["presets"][P]["verdicts"]["NET HARM"])),
    "verdict counts do not add up": lambda c: c["presets"][P]["verdicts"].__setitem__(
        "NET HARM", c["presets"][P]["verdicts"]["NET HARM"] + 1),
    "verdict counts disagree with the rows": lambda c: row(c).__setitem__(
        "verdict", next(v for v in ("NET BENEFIT", "NET HARM") if v != row(c)["verdict"])),
    "unexpected row key": lambda c: row(c).__setitem__("delivered_kwh_v2", 1.0),
    "unexpected statistics key": lambda c: c["presets"][P]["stats"].__setitem__(
        "delivered_kwh_v2", c["presets"][P]["stats"]["delivered_kwh"]),
    "unexpected statistic field": lambda c: c["presets"][P]["stats"]["delivered_kwh"].__setitem__("p99", 1.0),
    "unexpected preset section": lambda c: c["presets"][P].__setitem__("extra_section", {}),
    "unexpected top-level key": lambda c: c.__setitem__("summary", {}),
    "unexpected preset": lambda c: c["presets"].__setitem__("new_preset", copy.deepcopy(c["presets"][P])),
    "extension value is a string": lambda c: row(c).__setitem__("m_grp_P_cihh_avoided", "1.0"),
    "extension value is a bool": lambda c: row(c).__setitem__("s01_violations", True),
    "extension value is a list": lambda c: row(c).__setitem__("pc_EP1_LA_events_ppa", [1.0]),
    "extension stats missing a field": lambda c: (
        row(c).__setitem__("s01_violations", 0.0),
        c["presets"][P]["stats"].__setitem__("s01_violations", {"mean": 0.0})),
    "extension stats for a key no row has": lambda c: c["presets"][P]["stats"].__setitem__(
        "s02_ghost", c["presets"][P]["stats"]["delivered_kwh"]),
    "extension section of the wrong type": lambda c: c["presets"][P].__setitem__("safety_uncertainty", [1, 2]),
    "provenance of the wrong type": lambda c: c.__setitem__("provenance", "Mac"),
    "note no longer labels the output SIMULATED": lambda c: c.__setitem__("note", "paired experiments"),
}


@pytest.mark.parametrize("is_reference", MODES)
@pytest.mark.parametrize("what", list(SCHEMA_CHANGES))
def test_a_changed_type_or_schema_fails_in_every_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                      mod: dict[str, Any], reference: dict[str, Any],
                                                      is_reference: bool, what: str) -> None:
    code, rep = run(tmp_path, monkeypatch, mod, mutated(reference, SCHEMA_CHANGES[what]), is_reference)
    assert code == 1 and rep["structural_faults"] >= 1, rep


# ============================================================================== malformed or incomplete input

def _bytes(reference: dict[str, Any]) -> bytes:
    return json.dumps(reference).encode()


MALFORMED: dict[str, Callable[[dict[str, Any]], bytes | None]] = {
    "empty file": lambda ref: b"",
    "not JSON": lambda ref: b"benchmark: yes\n",
    "truncated": lambda ref: _bytes(ref)[: len(_bytes(ref)) // 2],
    "top level is a list": lambda ref: b"[1, 2, 3]",
    "top level is a string": lambda ref: b'"benchmark"',
    "NaN token": lambda ref: _bytes(ref).replace(b'"delivered_kwh": ', b'"delivered_kwh": NaN, "x": ', 1),
    "Infinity token": lambda ref: _bytes(ref).replace(b'"failed_kwh": ', b'"failed_kwh": Infinity, "x": ', 1),
    "duplicate key": lambda ref: _bytes(ref).replace(b'"delivered_kwh": ', b'"delivered_kwh": 0.0, "delivered_kwh": ',
                                                     1),
    "invalid UTF-8": lambda ref: b'{"note": "\xff\xfe"}',
    "missing file": lambda ref: None,
}


@pytest.mark.parametrize("is_reference", MODES)
@pytest.mark.parametrize("what", list(MALFORMED))
def test_malformed_or_missing_input_fails_with_a_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                        mod: dict[str, Any], reference: dict[str, Any],
                                                        is_reference: bool, what: str) -> None:
    code, rep = run(tmp_path, monkeypatch, mod, MALFORMED[what](reference), is_reference)
    assert code == 1 and rep["structural_faults"] >= 1 and not rep["exact"]


def test_malformed_inputs_are_detected_by_the_loader(mod: dict[str, Any], reference: dict[str, Any]) -> None:
    for what in ("NaN token", "Infinity token", "duplicate key", "top level is a list", "invalid UTF-8"):
        data = MALFORMED[what](reference)
        assert data is not None
        with pytest.raises(mod["MalformedInput"]):
            mod["load_strict"](data)


@pytest.mark.parametrize("is_reference", MODES)
def test_a_changed_reference_fails_in_every_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                 mod: dict[str, Any], reference: dict[str, Any],
                                                 is_reference: bool) -> None:
    fake = tmp_path / "reference.json"
    fake.write_text(json.dumps(reference))     # same content, different bytes: the published file is pinned by SHA
    monkeypatch.setitem(mod["main"].__globals__, "REFERENCE", fake)
    code, rep = run(tmp_path, monkeypatch, mod, reference, is_reference)
    assert code == 1 and rep["reference_unchanged"] is False


# ============================================================================== platform independence

def _reformat(reference: dict[str, Any]) -> bytes:
    """The same document as another platform might serialise it: other key order, no indentation, CRLF line ends,
    exponent notation, trailing zeros and a negative zero."""
    text = json.dumps(reference, sort_keys=False, separators=(",", ":"))
    text = text.replace('"share_negative":0.0', '"share_negative":-0.0')
    data = json.loads(text)

    def reorder(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: reorder(x[k]) for k in reversed(list(x))}
        if isinstance(x, list):
            return [reorder(v) for v in x]
        return x

    out = json.dumps(reorder(data), indent=2).replace("\n", "\r\n")
    v = row(reference)["delivered_kwh"]
    out = out.replace(f'"delivered_kwh": {json.dumps(v)}', f'"delivered_kwh": {v * 1000:.6f}e-3', 1)
    out = out.replace(f'"seeds_per_preset": {reference["seeds_per_preset"]}', '"seeds_per_preset":    10', 1)
    return out.encode()


@pytest.mark.parametrize("is_reference", MODES)
def test_platform_formatting_does_not_change_the_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                        mod: dict[str, Any], reference: dict[str, Any],
                                                        is_reference: bool) -> None:
    data = _reformat(reference)
    assert data != BENCH.read_bytes() and b"\r\n" in data and b"e-3" in data and b"-0.0" in data
    code, rep = run(tmp_path, monkeypatch, mod, data, is_reference)
    assert code == 0 and rep["exact"], (rep["structural"], rep["first_differences"])
    assert rep["candidate_sha256"] != rep["reference_sha256"]   # not a whole-file hash comparison


def test_the_result_does_not_depend_on_this_platform(mod: dict[str, Any], reference: dict[str, Any]) -> None:
    """compare() is a pure function of the two documents: the platform only selects the exit policy in main()."""
    cand = mutated(reference, lambda c: row(c).__setitem__("delivered_kwh", 0.0))
    a = mod["compare"](reference, cand)
    assert a == mod["compare"](reference, json.loads(json.dumps(cand)))
    assert "mode" not in a and a["differences"] == 1 and a["structural_faults"] == 0
    assert all(math.isfinite(v["max_abs_diff"]) for v in a["differences_by_key"].values())


def test_no_candidate_key_is_silently_ignored(mod: dict[str, Any], reference: dict[str, Any]) -> None:
    """Every key in a candidate is historical (compared), an approved extension (checked) or excluded by name."""
    cand = mutated(reference, with_extensions)
    res = mod["compare"](reference, cand)
    assert set(res["excluded"]) == {"provenance", "note"}
    top_known = {*mod["TOP_LEVEL_DESIGN"], *res["excluded"], "presets", *mod["APPROVED_TOP_LEVEL_EXTENSIONS"]}
    assert set(cand) <= top_known
    pat = mod["APPROVED_ROW_EXTENSIONS"]
    hist = {*mod["LEGACY_ROW_KEYS"], "seed", "verdict"}
    for pr in cand["presets"].values():
        assert set(pr) <= {*mod["PRESET_SECTIONS"], *mod["APPROVED_PRESET_EXTENSIONS"]}
        assert all(k in hist or pat.match(k) for r in pr["rows"] for k in r)
        assert all(k in hist or pat.match(k) for k in pr["stats"])
