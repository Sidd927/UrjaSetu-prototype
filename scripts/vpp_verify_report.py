"""Check a downloaded UrjaSetu event report without the server: its content digest and its audit chain.

    .venv/bin/python scripts/vpp_verify_report.py path/to/report.json

A pass means the file is unchanged since the demo wrote it. It does not prove who wrote it, because nothing is signed,
and the energy, homes and prices inside are simulated.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from urjasetu.lab.audit import verify


def check(document: dict[str, Any]) -> list[str]:
    """Problems found, in plain words. An empty list means the file is as it was written."""
    body = dict(document.get("data", document))  # the file as downloaded wraps the report in the labelled answer
    said, audit = body.pop("content_sha256", None), body.get("audit")
    if not isinstance(said, str) or not isinstance(audit, dict) or not isinstance(audit.get("entries"), list):
        return ["This is not an UrjaSetu event report."]
    problems = []
    if hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest() != said:
        problems.append("The content does not match its digest, so something in the file was changed.")
    ok, bad = verify(audit["entries"], audit.get("head"), audit.get("count"))
    if not ok:
        problems.append(f"The audit trail breaks at entry {bad}.")
    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: vpp_verify_report.py path/to/report.json")
        return 2
    try:
        document = json.loads(Path(argv[0]).read_text())
    except (OSError, ValueError) as e:
        print(f"Could not read the file: {e}")
        return 2
    problems = check(document) if isinstance(document, dict) else ["This is not an UrjaSetu event report."]
    if problems:
        print("\n".join(problems))
        return 1
    audit = document.get("data", document)["audit"]
    print(
        f"Unchanged: content digest and all {audit['count']} audit entries agree. SIMULATED. Not signed, so this does not show who wrote it."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
