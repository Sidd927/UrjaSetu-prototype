"""WS-01: four fingerprints, exact run_id composition, classification and import direction (Stage 4 v1.3, 02 C.1)."""

from __future__ import annotations

import ast
import hashlib
import shutil
from pathlib import Path

import pytest

from urjasetu.lab import provenance as pv
from urjasetu.lab.config import load_preset

LAB = pv.LAB_DIR
LAYER = {**{m: "physics" for m in pv.PHYSICS_MODULES}, **{m: "orchestration" for m in pv.ORCHESTRATION_MODULES},
         **{m: "measurement" for m in pv.MEASUREMENT_MODULES}, **{m: "harness" for m in pv.HARNESS_MODULES}}
ALLOWED = {"physics": {"physics"}, "orchestration": {"physics", "orchestration"},
           "measurement": {"physics", "measurement"}, "harness": {"physics", "orchestration", "measurement", "harness"}}


def test_every_lab_module_is_classified_exactly_once() -> None:
    sets = [set(s) for s in pv.FINGERPRINT_SETS.values()]
    assert sum(len(s) for s in sets) == len(set().union(*sets)), "a module is in two fingerprint sets"
    assert set(pv.all_lab_modules()) == set().union(*sets), "unclassified or missing lab module"


def _lab_imports(rel: str) -> set[str]:
    tree = ast.parse((LAB / rel).read_text())
    pkg = Path(rel).parent.parts
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level > 0:
            base = list(pkg[: len(pkg) - (node.level - 1)]) if node.level > 1 else list(pkg)
            mod = "/".join([*base, *(node.module.split(".") if node.module else [])])
            if node.module is None:  # "from . import x" / "from .. import __version__"
                for a in node.names:
                    cand = "/".join([*base, a.name]) + ".py"
                    out.add(cand if (LAB / cand).exists() else "__init__.py")
            else:
                cand = mod + ".py"
                out.add(cand if (LAB / cand).exists() else mod + "/__init__.py")
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("urjasetu.lab"):
            rest = node.module.split(".")[2:]
            out.add("/".join(rest) + ".py" if rest else "__init__.py")
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.startswith("urjasetu.lab."):
                    out.add("/".join(a.name.split(".")[2:]) + ".py")
    return {m for m in out if m in LAYER}


@pytest.mark.parametrize("rel", sorted(LAYER))
def test_import_direction(rel: str) -> None:
    """physics imports only physics; orchestration only physics; measurement physics+measurement; nothing but the
    harness may import the harness (02 C.1, REQ-PROV-03). Function-local imports are included (ast.walk)."""
    layer = LAYER[rel]
    bad = {m: LAYER[m] for m in _lab_imports(rel) if LAYER[m] not in ALLOWED[layer]}
    assert not bad, f"{rel} ({layer}) imports {bad}"


def test_run_id_formula_is_exact() -> None:
    from urjasetu.lab.safety import GATE_VERSION
    from urjasetu.lab.synth import SYNTH_VERSION

    cfg = load_preset("normal")
    f = pv.FINGERPRINTS
    expected = "run_" + hashlib.sha256("|".join([pv.RUN_ID_SCHEME, cfg.canonical_json(), SYNTH_VERSION, GATE_VERSION,
                                                  f["physics_fp"], f["orchestration_fp"],
                                                  f["measurement_fp"]]).encode()).hexdigest()[:32]
    assert pv.run_id_for(cfg) == expected
    assert len(expected) == 36


def test_fingerprints_are_full_sha256() -> None:
    assert set(pv.FINGERPRINTS) == {"physics_fp", "orchestration_fp", "measurement_fp", "harness_fp"}
    assert all(len(v) == 64 and int(v, 16) >= 0 for v in pv.FINGERPRINTS.values())


@pytest.fixture()
def lab_copy(tmp_path: Path) -> Path:
    dst = tmp_path / "lab"
    shutil.copytree(LAB, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return dst


def _ids(lab_dir: Path) -> tuple[dict[str, str], str]:
    fps = pv.fingerprints(lab_dir)
    return fps, pv.run_id_for(load_preset("normal"), fps)


def test_copy_has_identical_fingerprints(lab_copy: Path) -> None:
    assert pv.fingerprints(lab_copy) == pv.FINGERPRINTS


@pytest.mark.parametrize(("rel", "changed"), [
    ("runner.py", {"harness_fp"}),          # presentation / bundle assembly
    ("report.py", {"harness_fp"}),          # CSV / HTML formatting
    ("cli.py", {"harness_fp"}),             # CLI printing
    ("orchestration.py", {"orchestration_fp"}),
    ("measure.py", {"measurement_fp"}),
    ("summary_stats.py", {"measurement_fp"}),
    ("engine.py", {"physics_fp"}),
])
def test_run_id_sensitivity(lab_copy: Path, rel: str, changed: set[str]) -> None:
    before, rid_before = _ids(lab_copy)
    p = lab_copy / rel
    p.write_text(p.read_text() + "\n# sensitivity-test edit\n")
    after, rid_after = _ids(lab_copy)
    assert {k for k in before if before[k] != after[k]} == changed
    assert (rid_after != rid_before) == (changed != {"harness_fp"}), "harness-only edits must not change run_id"


def test_line_endings_do_not_change_fingerprints(lab_copy: Path) -> None:
    before, _ = _ids(lab_copy)
    p = lab_copy / "engine.py"
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
    assert _ids(lab_copy)[0] == before


def test_versions_block_reports_all_fingerprints_and_legacy() -> None:
    v = pv.versions_block()
    for k in ("physics_fp", "orchestration_fp", "measurement_fp", "harness_fp", "run_id_scheme", "code_fingerprint"):
        assert k in v
    assert v["code_fingerprint"] == pv.LEGACY_CODE_FINGERPRINT and len(v["code_fingerprint"]) == 12


def test_bundle_meta_uses_new_run_id(bundle) -> None:  # type: ignore[no-untyped-def]
    assert bundle["meta"]["run_id"].startswith("run_") and len(bundle["meta"]["run_id"]) == 36
    assert bundle["meta"]["versions"]["run_id_scheme"] == pv.RUN_ID_SCHEME


def test_environment_and_invocation_records() -> None:
    rec = pv.invocation_record(["test"])
    assert rec["environment"]["packages"]["numpy"]
    assert rec["environment"]["constraints_txt_sha256"]
    assert "git_commit" in rec and "git_dirty" in rec
