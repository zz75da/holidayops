"""Mutation score gate (deep gates): mutmut's CI stats against the target, survivors with decisions.

Score = killed (incl. timeouts) / (killed + survived + timeouts + suspicious + no tests): a
mutant no test runs counts against the score. Each surviving mutant is listed with its
decision from ``docs/readiness/mutation-decisions.toml`` (test added, or accepted with a
reason); undecided survivors are listed as such. Fails when the score is below the target.

    python infra/ci/mutation_score.py --results mutation-results.txt \
        [--stats .mutants/mutmut-cicd-stats.json] [--decisions FILE] [--min-score 70] [--out MD]
"""

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

_LINE = re.compile(r"^\s*([\w.]+__mutmut_\d+):\s*(\w[\w ]*)$")


def survivors(results_text: str) -> list[str]:
    return [
        m.group(1)
        for line in results_text.splitlines()
        if (m := _LINE.match(line)) and m.group(2).strip() in {"survived", "no tests"}
    ]


def score(stats: dict[str, int]) -> tuple[float, int]:
    killed = stats.get("killed", 0) + stats.get("timeout", 0)
    total = killed + sum(stats.get(k, 0) for k in ("survived", "suspicious", "no_tests"))
    return (100.0 * killed / total if total else 0.0), total


def summary(
    stats: dict[str, int], names: list[str], decisions: dict[str, str], target: float
) -> str:
    value, total = score(stats)
    state = "PASS" if value >= target and total else "FAIL"
    lines = [
        "# Mutation testing",
        "",
        f"**{state}**: score {value:.1f} % on {total} mutants (target >= {target:.0f} %).",
        "",
        "| Outcome | Count |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v} |" for k, v in sorted(stats.items())]
    lines += ["", "## Surviving mutants", ""]
    if not names:
        lines.append("None.")
    else:
        lines += ["| Mutant | Decision |", "|---|---|"]
        lines += [f"| `{n}` | {decisions.get(n, '**undecided**')} |" for n in names]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--stats", type=Path, default=Path(".mutants/mutmut-cicd-stats.json"))
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--min-score", type=float, default=70.0)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if not args.stats.exists():
        print(f"FAIL no mutmut stats at {args.stats}: the run did not complete")
        return 1
    raw = json.loads(args.stats.read_text(encoding="utf-8"))
    stats = {k: int(v) for k, v in raw.items() if isinstance(v, int)}
    names = survivors(args.results.read_text(encoding="utf-8")) if args.results.exists() else []
    decisions: dict[str, str] = {}
    if args.decisions and args.decisions.exists():
        decisions = tomllib.loads(args.decisions.read_text(encoding="utf-8")).get("mutants", {})
    text = summary(stats, names, decisions, args.min_score)
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    # Mutant names of methods contain "ǁ": a Windows console (cp1252) cannot print it.
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")
    print(text)
    value, total = score(stats)
    return 0 if total and value >= args.min_score else 1


if __name__ == "__main__":
    sys.exit(main())
