"""Offline demonstration of the reliability investigation workbench (inv-1.0) on the SYNTHETIC seeded fixture.

    python -m urjasetu.investigate.cli demo [--as-of 2025-06-30] [--lookback 28] [--budget 3]

Writes a new ``runs/investigate/<UTC>-<hex>/`` directory (report.json, queue.csv and a SHA-256 manifest) and prints a
summary. The same inputs always give the same ``content_sha256``: the report leaves its wall-clock fields out of the
hash. Nothing is sent anywhere, and no real data is read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import prioritise as pr
from .service import ENGINE_VERSION, LABEL, Workbench


def _demo(args: argparse.Namespace) -> int:
    from ..lab.provenance import environment_record, git_record
    from ..lab.safe_io import new_output_dir

    wb = Workbench()
    p = pr.Params(as_of=args.as_of, lookback=args.lookback, budget=args.budget)
    try:
        rep = wb.report(p)
    except (ValueError, LookupError) as e:
        print(f"refusing: {e}", file=sys.stderr)
        return 2
    csv = wb.report_csv(p)
    with new_output_dir("investigate", root=args.root) as d:  # SafeDir handle named d (repo raw-write scan)
        d.write_text("report.json", json.dumps(rep, indent=1, sort_keys=True))
        d.write_text("queue.csv", csv)
        d.write_manifest({"label": LABEL, "tag": "inv-demo-report", "engine": ENGINE_VERSION,
                          "params": {"as_of": p.as_of, "lookback": p.lookback, "budget": p.budget},
                          "content_sha256": rep["content_sha256"], "provenance": rep["provenance"],
                          "git": git_record(), "environment": environment_record(),
                          "definitions": "docs/workbench/00_PRODUCT_DECISION.md"})
    q: dict[str, Any] = rep["queue"]
    cmp = rep["comparison"]
    print(json.dumps({
        "out": str(d.path), "label": LABEL, "content_sha256": rep["content_sha256"],
        "as_of": rep["times"]["as_of"], "window": q["window"], "budget": q["budget"],
        "queue": [f'{i["rank"]:>2} {i["location"]} {i["status"]}: {i["features"]["n_sustained"]} sustained '
                  f'({i["features"]["sustained_min"]} min), {i["features"]["n_brief"]} brief, '
                  f'{i["features"]["n_ambiguous"]} ambiguous' for i in q["items"]],
        "abstained": [f'{a["location"]}: {", ".join(c["code"] for c in a["abstentions"])}' for a in q["abstentions"]],
        "retrospective_hits": ({m["method"]: m["hits"] for m in cmp["methods"]} if cmp["available"] else cmp["why"]),
    }, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="urjasetu.investigate.cli", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    demo = sub.add_parser("demo", help="write the default investigation report for the SYNTHETIC fixture")
    demo.add_argument("--as-of", default="2025-06-30", help="a Monday in the fixture period (decision time 06:00 IST)")
    demo.add_argument("--lookback", type=int, default=28, choices=pr.LOOKBACKS)
    demo.add_argument("--budget", type=int, default=3)
    demo.add_argument("--root", type=Path, default=None, help="output root (default runs/)")
    args = ap.parse_args(argv)
    return _demo(args)


if __name__ == "__main__":
    sys.exit(main())
