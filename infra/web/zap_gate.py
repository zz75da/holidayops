"""ZAP gate: fail on any Medium or High alert that has no written acceptance.

Reads ZAP's traditional JSON reports (``zap-baseline.py -J``, ``zap-api-scan.py -J``) and
``docs/security/zap-accepted.toml`` (``[accepted."<plugin id>"]`` with ``reason`` and
``until``). Low and informational alerts are listed, never blocking. ``--report`` writes a
Markdown summary.
"""

import argparse
import json
import sys
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ACCEPTED = ROOT / "docs" / "security" / "zap-accepted.toml"
RISKS = {0: "Informational", 1: "Low", 2: "Medium", 3: "High"}
BLOCKING = 2


@dataclass(frozen=True)
class Alert:
    plugin: str
    name: str
    risk: int
    count: int
    site: str


def alerts(report: dict[str, Any]) -> list[Alert]:
    out = []
    for site in report.get("site", []):
        for a in site.get("alerts", []):
            out.append(
                Alert(
                    plugin=str(a["pluginid"]),
                    name=str(a["alert"]),
                    risk=int(a["riskcode"]),
                    count=len(a.get("instances", [])) or int(a.get("count", 1)),
                    site=str(site.get("@name", "")),
                )
            )
    return out


def accepted(path: Path, today: date) -> dict[str, str]:
    """Plugin id -> reason, for acceptances not yet expired."""
    if not path.exists():
        return {}
    data = tomllib.loads(path.read_text(encoding="utf-8")).get("accepted", {})
    return {
        plugin: entry["reason"]
        for plugin, entry in data.items()
        if date.fromisoformat(str(entry["until"])) >= today
    }


def blocking(found: list[Alert], ok: dict[str, str]) -> list[Alert]:
    return [a for a in found if a.risk >= BLOCKING and a.plugin not in ok]


def render(found: list[Alert], ok: dict[str, str], bad: list[Alert]) -> str:
    lines = [
        "# ZAP scan",
        "",
        "| site | alert (plugin) | risk | instances | decision |",
        "|---|---|---|---|---|",
    ]
    for a in sorted(found, key=lambda a: (-a.risk, a.site, a.plugin)):
        if a in bad:
            decision = "**BLOCKS**"
        elif a.plugin in ok:
            decision = f"accepted: {ok[a.plugin]}"
        else:
            decision = "listed"
        lines.append(
            f"| {a.site} | {a.name} ({a.plugin}) | {RISKS.get(a.risk, a.risk)} | {a.count} "
            f"| {decision} |"
        )
    lines += ["", f"Verdict: {'FAIL' if bad else 'PASS'} ({len(bad)} blocking)", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--accepted", type=Path, default=ACCEPTED)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)
    found: list[Alert] = []
    for path in args.reports:
        if not path.exists():
            print(f"ZAP gate: report missing, the scan did not run: {path}", file=sys.stderr)
            return 1
        found += alerts(json.loads(path.read_text(encoding="utf-8")))
    ok = accepted(args.accepted, date.today())
    bad = blocking(found, ok)
    text = render(found, ok, bad)
    if args.report:
        args.report.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
