"""Maintainability index gate: no module below rank B (MI < 10), report the lowest ones.

Reads ``radon mi -j`` output (a JSON file). radon ranks A (MI >= 20), B (10-19), C (< 10);
rank C is "extremely low maintainability" and fails. ``--report`` writes a Markdown table.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

FAIL_BELOW = 10.0


def modules(data: dict[str, Any]) -> list[tuple[str, float, str]]:
    """(path, MI, rank) for every analysed module, lowest MI first; errors raise."""
    out = []
    for path, entry in data.items():
        if "error" in entry:
            raise ValueError(f"radon could not analyse {path}: {entry['error']}")
        out.append((path.replace("\\", "/"), float(entry["mi"]), str(entry["rank"])))
    return sorted(out, key=lambda m: (m[1], m[0]))


def failures(mods: list[tuple[str, float, str]]) -> list[tuple[str, float, str]]:
    return [m for m in mods if m[1] < FAIL_BELOW]


def report(mods: list[tuple[str, float, str]], lowest: int = 10) -> str:
    ranks = {r: sum(1 for m in mods if m[2] == r) for r in "ABC"}
    lines = [
        "| module | MI | rank |",
        "|---|---|---|",
        *(f"| `{p}` | {mi:.1f} | {rank} |" for p, mi, rank in mods[:lowest]),
        "",
        f"{len(mods)} modules: {ranks['A']} A, {ranks['B']} B, {ranks['C']} C "
        f"(gate: none below {FAIL_BELOW:.0f}).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("radon_json", type=Path)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    mods = modules(json.loads(args.radon_json.read_text(encoding="utf-8")))
    if not mods:
        print("maintainability index: no module analysed", file=sys.stderr)
        return 1
    if args.report:
        args.report.write_text(report(mods), encoding="utf-8", newline="\n")
    bad = failures(mods)
    for path, mi, rank in bad:
        print(f"{path}: MI {mi:.1f} (rank {rank}) below {FAIL_BELOW:.0f}", file=sys.stderr)
    low = mods[0]
    print(f"maintainability index: {len(mods)} modules, lowest {low[0]} {low[1]:.1f}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
