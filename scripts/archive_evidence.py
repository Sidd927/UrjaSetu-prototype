"""Preserve verification evidence in a durable, version-controllable archive (Stage 5B, F-07).

Copies existing artifacts (read-only) into a NEW directory ``evidence/<series>/<label>/<UTC>-<hex>/`` through the safe
writer: exclusive create, atomic publication, protected paths refused, nothing ever overwritten. ``evidence/`` is not
deleted by ``make clean`` and is not git-ignored. The archive MANIFEST.json records, for every file, its source path,
size, source modification time and SHA-256 (verified equal after copying); whether the source directory's own
MANIFEST.json verified; the archiving interpreter's platform and environment; and the CURRENT code fingerprints, which
are labelled as the archiver's and are NOT the fingerprints that produced the archived artifacts (those are inside the
artifacts' own provenance). A free-text NOTES.md states what the archive does and does not contain.

After an archive is created, add its directory to protected_paths.txt (a reviewed edit) so that no writer can add to
it later.

Run:
    .venv/bin/python scripts/archive_evidence.py --series stage4-ws01-ws02 --label g1-baseline \
        --notes notes.md SRC [SRC ...]
SRC may be a file or a directory (all regular files directly inside it are copied).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _flat_name(src: Path) -> str:
    try:
        rel = src.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        rel = f"external/{src.parent.name}/{src.name}"
    return rel.replace("/", "__")


NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _plain_component(value: str, what: str) -> str:
    """--series and --label become path components under evidence/: lower-case plain names only (no '/', no '..',
    not absolute), so an archive can never be created outside evidence/<series>/<label>/."""
    if not NAME_RE.match(value) or ".." in value:
        raise SystemExit(f"refused: {what} must be a plain lower-case name ([a-z0-9._-], no '..'), got {value!r}")
    return value


def main(argv: list[str] | None = None) -> int:
    from urjasetu.lab.provenance import FINGERPRINTS, environment_record, git_record, reference_platform_status, utc_now
    from urjasetu.lab.safe_io import new_output_dir, verify_manifest

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--series", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--notes", required=True, help="a Markdown file describing the archive (copied as NOTES.md)")
    ap.add_argument("sources", nargs="+")
    args = ap.parse_args(argv)
    series, label = _plain_component(args.series, "--series"), _plain_component(args.label, "--label")
    started = utc_now()
    files: list[Path] = []
    source_dirs: dict[str, dict[str, object]] = {}
    for s in map(Path, args.sources):
        if s.is_dir():
            if (s / "MANIFEST.json").exists():
                body = json.loads((s / "MANIFEST.json").read_text())
                fmt = "stage5b (complete marker)" if "complete" in body else "pre-stage5b (no complete marker)"
                ok, why = verify_manifest(s, require_complete=False)
            else:
                fmt, ok, why = "none", None, "no MANIFEST.json"
            source_dirs[str(s)] = {"manifest_format": fmt, "manifest_hashes_verified": ok, "detail": why}
            files += sorted(p for p in s.iterdir() if p.is_file() and not p.is_symlink())
        elif s.is_file() and not s.is_symlink():
            files.append(s)
        else:
            raise SystemExit(f"not a regular file or directory: {s}")
    names = [_flat_name(f) for f in files]
    if len(set(names)) != len(names):
        raise SystemExit("two sources map to the same archive name")
    records = []
    with new_output_dir(label, root=ROOT / "evidence" / series) as d:
        d.write_bytes("NOTES.md", Path(args.notes).read_bytes())
        for f, name in zip(files, names, strict=True):
            data = f.read_bytes()
            d.write_bytes(name, data)
            st = f.stat()
            records.append({"archive_name": name, "source_path": str(f.resolve()), "bytes": len(data),
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "source_mtime_utc": datetime.fromtimestamp(st.st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
        d.write_manifest({"series": series, "label": label, "archived_started_utc": started,
                          "archived_finished_utc": utc_now(), "sources": records, "source_directories": source_dirs,
                          "archiver": {"code_fingerprints_at_archiving": FINGERPRINTS,
                                       "note": "fingerprints of the code that ARCHIVED; the archived artifacts record "
                                               "their own producing fingerprints in their provenance",
                                       **git_record(), "reference_platform": reference_platform_status(),
                                       "environment": environment_record()},
                          "status": "SIMULATED results on SYNTHETIC data; verification evidence only"})
    for r in records:  # verify the published copies byte for byte
        if hashlib.sha256((d.path / r["archive_name"]).read_bytes()).hexdigest() != r["sha256"]:
            raise SystemExit(f"copy mismatch: {r['archive_name']}")
    print(json.dumps({"archive": str(d.path), "files": len(records) + 1, "source_directories": source_dirs}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
