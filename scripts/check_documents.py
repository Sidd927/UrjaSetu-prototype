"""Checks the documents of this repository. Standard library only: python3 scripts/check_documents.py

1. every relative link and every heading anchor in every Markdown file leads somewhere;
2. the headline figures of README.md equal what the published result files give, worked out again from their rows;
3. the approved deck has its approved checksum;
4. PUBLIC_COPY_MANIFEST.sha256 names every tracked file with its present hash.

It writes nothing. ``--print-manifest`` prints a new manifest instead of checking.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "PUBLIC_COPY_MANIFEST.sha256"
DECK = "submission/final_pitch_deck/final_candidate/UrjaSetu_Final_Round_Pitch_Deck_Final_Candidate.pdf"
DECK_SHA256 = "a20933c06996be585ed24bb972c0208b7632c26732d76cabbce113fd21709c07"
LINK = re.compile(r"!?\[(?:[^\]\[]|\[[^\]]*\])*\]\(([^()\s]+(?:\([^()]*\))?[^()\s]*)\)|(?:href|src)=\"([^\"]+)\"")


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode()
    return sorted(f for f in out.split("\0") if f)


def sha256(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def prose(path: Path) -> str:
    """The text without fenced code blocks."""
    return re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)


def anchors(path: Path) -> set[str]:
    """Heading anchors as GitHub makes them."""
    seen: dict[str, int] = {}
    out: set[str] = set()
    for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", prose(path), flags=re.M):
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
        out.add(f"{slug}-{seen[slug]}" if slug in seen else slug)
        seen[slug] = seen.get(slug, 0) + 1
    return out


def check_links(files: list[str]) -> tuple[int, list[str]]:
    count, bad = 0, []
    for name in (f for f in files if f.endswith(".md")):
        here = ROOT / name
        for match in LINK.finditer(re.sub(r"`[^`\n]*`", "", prose(here))):
            target = unquote(match.group(1) or match.group(2))
            if re.match(r"[a-z]+:", target):
                continue
            count += 1
            path, _, anchor = target.partition("#")
            goal = (here.parent / path).resolve() if path else here
            if not goal.exists() or not goal.is_relative_to(ROOT):
                bad.append(f"{name}: no such file: {target}")
            elif anchor and goal.suffix == ".md" and anchor not in anchors(goal):
                bad.append(f"{name}: no such heading: {target}")
    return count, bad


def check_figures() -> tuple[int, list[str]]:
    results = ROOT / "docs/vpp/results"
    evenings = json.loads((results / "demo_evenings.json").read_text())
    every = json.loads((results / "demo_evenings_missed.json").read_text())["rows"]
    events = [r for r in evenings["rows"] if r["event"]]
    without = evenings["rows_without_grid_check"]
    cuts = [r["shortage_cut_kwh"] for r in events]
    baseline, cut = sum(r["shortage_kwh"] for r in every), sum(cuts)
    short = [r for r in every if r["shortage_kwh"] > 0.1]

    def overload(rows: list[dict]) -> int:
        return sum((r.get("phase_new_over_minutes") or 0) + (r.get("phase_worse_minutes") or 0) for r in rows)

    def given(rows: list[dict]) -> float:
        return sum(r.get("delivered_kwh") or 0 for r in rows)

    before, after = overload(without), overload(events)
    expected = [
        f"| Shortage without UrjaSetu | {baseline:.1f} kWh |",
        f"**{cut:.1f} kWh, or {cut / baseline:.1%}**",
        f"| Evenings that ran short | {len(short)} of {len(every)} |",
        f"called for no event | {sum(not r['event'] for r in short)} of {len(short)} |",
        f"| {len(events)}: shortage fell on {sum(c > 1e-9 for c in cuts)}, "
        f"did not change on {sum(abs(c) <= 1e-9 for c in cuts)}, grew on {sum(c < -1e-9 for c in cuts)} |",
        f"| {before:,} minutes | **{after:,} minutes, about {1 - after / before:.0%} less** |",
        f"| {given(without):.1f} kWh | {given(events):.1f} kWh |",
    ]
    for kind in ("typical", "favourable", "adverse"):
        row = evenings["chosen"][kind]["row"]
        digits = 3 if kind == "adverse" else 2
        left = row["shortage_kwh"] - row["shortage_cut_kwh"]
        expected.append(f"{row['shortage_kwh']:.{digits}f} to {left:.{digits}f} kWh")
        expected.append(f"| {row['completed']} of {row['asked']} | −₹{-row['combined_net_inr']:.2f} |")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    return len(expected), [f"README.md does not say: {e}" for e in expected if e not in readme]


def main() -> int:
    files = tracked()
    listed = {f: sha256(f) for f in files if f != MANIFEST}
    if "--print-manifest" in sys.argv[1:]:
        print("\n".join(f"{h}  {f}" for f, h in listed.items()))
        return 0
    links, bad = check_links(files)
    figures, wrong = check_figures()
    bad += wrong
    if sha256(DECK) != DECK_SHA256:
        bad.append(f"{DECK}: not the approved deck")
    lines = (ROOT / MANIFEST).read_text(encoding="utf-8").splitlines()
    manifest = {name: digest for digest, name in (line.split("  ", 1) for line in lines if line)}
    bad += [f"{MANIFEST}: wrong or missing: {f}" for f in sorted(listed) if manifest.get(f) != listed[f]]
    bad += [f"{MANIFEST}: names a file that is not tracked: {f}" for f in sorted(manifest.keys() - listed.keys())]
    print("\n".join(bad) or f"Documents are in order: {links} links, {figures} figures, the deck, {len(listed)} files.")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
