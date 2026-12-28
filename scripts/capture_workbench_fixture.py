"""Capture a trimmed copy of the /api/investigate responses for the web component tests.

The output is engine output on the SYNTHETIC seeded fixture (inv-fixture-1, seed 20261224), trimmed so the test file
stays small. Regenerate after any change to the API contract:

    PYTHONPATH=src python scripts/capture_workbench_fixture.py > web/src/test/workbench-fixture.json

It prints to stdout: web/src is a protected path that no repository writer may modify (src/urjasetu/lab/safe_io.py).
"""

from __future__ import annotations

import json
import sys

from fastapi.testclient import TestClient

from urjasetu.investigate import api

CLOCKS = ("ingested_at", "processed_at")


def _steady(obj: object) -> object:
    """Pin wall-clock fields so the file only changes when the contract or the data change."""
    if isinstance(obj, dict):
        return {k: ("2026-12-24T00:00:00Z" if k in CLOCKS else _steady(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_steady(v) for v in obj]
    return obj


def main() -> int:
    c = TestClient(api.app)
    c.post("/reset")
    meta = c.get("/meta").json()
    queue = c.get("/queue").json()
    queue["queue"]["items"] = queue["queue"]["items"][:4]
    queue["queue"]["abstentions"] = queue["queue"]["abstentions"][:1]
    first = queue["queue"]["items"][0]["location"]
    held = queue["queue"]["abstentions"][0]["location"]
    detail = c.get(f"/locations/{first}").json()
    busiest = max(detail["days"], key=lambda d: d["no_supply_min"])["day"]
    day = c.get(f"/locations/{first}/days/{busiest}").json()
    held_detail = c.get(f"/locations/{held}").json()
    out = {
        "_note": "Captured from the inv-1.0 API on the SYNTHETIC fixture and trimmed; not real data. "
                 "Regenerate: PYTHONPATH=src python scripts/capture_workbench_fixture.py > web/src/test/workbench-fixture.json",
        "meta": meta, "queue": queue, "detail": detail, "day": day, "held_detail": held_detail,
    }
    sys.stdout.write(json.dumps(_steady(out), separators=(",", ":"), sort_keys=True) + "\n")
    print(f"captured: first={first} day={busiest} held={held}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
