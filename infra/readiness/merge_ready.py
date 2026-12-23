"""Merge readiness: run the fast gates locally, read CI and deep gates, write the report.

    python infra/readiness/merge_ready.py [--skip-local] [--skip-ci] [--out docs/merge-readiness.md]

Local fast gates: lint, format, types, lock, pins, pip-audit, bandit, licenses, OpenAPI
contract, readiness rubrics, unit tests. From GitHub (``gh``): the CI and CodeQL runs of the
current commit (all jobs, including the database tests, E2E, hadolint and dependency review)
and the latest "Deep gates" run, which must be green and younger than 24 hours. The verdict is
READY only when every gate passes and nothing blocks; each blocking item is listed.
"""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("rubrics", ROOT / "infra/readiness/rubrics.py")
if _spec is None or _spec.loader is None:
    raise ImportError("infra/readiness/rubrics.py not found")
rubrics = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rubrics)

DEEP_MAX_AGE = timedelta(hours=24)
LICENSES_ENV = ".venv-licenses"


@dataclass
class Gate:
    name: str
    ok: bool
    detail: str = ""
    seconds: float | None = None


@dataclass
class Report:
    local: list[Gate] = field(default_factory=list)
    ci: list[Gate] = field(default_factory=list)
    deep: list[Gate] = field(default_factory=list)
    blocking: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _python(env: str) -> str:
    sub = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    return str(ROOT / env / sub)


MI_JSON = ".merge-ready-mi.json"
PACKAGE_NAMES = ["holidayops_core", "holidayops_api", "holidayops_bo"]
SOURCES = ["packages/holidayops_core/src", "services/api/src", "services/backoffice/src"]
PACKAGES = [f"{src}/{pkg}" for src, pkg in zip(SOURCES, PACKAGE_NAMES, strict=True)]
XENON = ["uvx", "--from", "xenon==0.9.3", "xenon"]
PYLINT = ["uvx", "--from", "pylint==3.3.9", "pylint", "--disable=all"]
DUPLICATES = [
    "--enable=duplicate-code",
    "--min-similarity-lines=6",
    "--ignore-imports=y",
    "--ignore-docstrings=y",
    "--ignore-comments=y",
    "--ignore-signatures=y",
    "--ignore=migrations",
]


def maintainability_commands() -> list[tuple[str, list[list[str]]]]:
    """ISO 25010 maintainability: complexity, MI, dead code, duplicates, layering."""
    radon = ["uvx", "--from", "radon==6.0.1", "radon"]
    return [
        (
            "complexity (xenon, no block worse than C)",
            [[*XENON, "--max-absolute", "C", "packages/holidayops_core/src", "services/api/src"]],
        ),
        (
            "maintainability index (radon, none below 10)",
            [
                [*radon, "mi", "-j", "-O", MI_JSON, *SOURCES, "-e", "*/migrations/*"],
                ["uv", "run", "--frozen", "python", "infra/ci/maintainability_index.py", MI_JSON],
            ],
        ),
        ("dead code (vulture + whitelist)", [["uvx", "--from", "vulture==2.14", "vulture"]]),
        (
            "duplicate code (pylint, 6 lines)",
            [[*PYLINT, *DUPLICATES, *PACKAGES]],
        ),
        ("import contracts (import-linter)", [["uv", "run", "--frozen", "lint-imports"]]),
    ]


def local_commands() -> list[tuple[str, list[list[str]]]]:
    lic_json = str(ROOT / ".merge-ready-licenses.json")
    return [
        ("ruff check", [["uv", "run", "--frozen", "ruff", "check", "."]]),
        ("ruff format", [["uv", "run", "--frozen", "ruff", "format", "--check", "."]]),
        (
            "mypy strict",
            [
                [
                    "uv",
                    "run",
                    "--frozen",
                    "mypy",
                    "packages/holidayops_core/src",
                    "services/api/src",
                    "services/backoffice/src",
                ]
            ],
        ),
        ("lock up to date", [["uv", "lock", "--check"]]),
        (
            "pinned dependencies and actions",
            [["uv", "run", "--frozen", "python", "infra/ci/check_pins.py"]],
        ),
        (
            "pip-audit (all groups and extras, then canary)",
            [
                ["uv", "run", "--frozen", "python", "infra/ci/dependency_audit.py"],
                ["uv", "run", "--frozen", "python", "infra/ci/dependency_audit.py", "--canary"],
            ],
        ),
        (
            "bandit",
            [
                [
                    "uvx",
                    "--from",
                    "bandit[toml]==1.9.4",
                    "bandit",
                    "-c",
                    "pyproject.toml",
                    "-r",
                    "packages",
                    "services",
                    "-q",
                ]
            ],
        ),
        (
            "licenses",
            [
                ["uv", "sync", "--all-packages", "--frozen", "--no-dev", "-q"],
                [
                    "uvx",
                    "--from",
                    "pip-licenses==6.0.2",
                    "pip-licenses",
                    "--python",
                    _python(LICENSES_ENV),
                    "--from",
                    "mixed",
                    "--format",
                    "json",
                    "--with-urls",
                    "--output-file",
                    lic_json,
                ],
                ["uv", "run", "--frozen", "python", "infra/ci/check_licenses.py", lic_json],
            ],
        ),
        ("OpenAPI contract", [["uv", "run", "--frozen", "holidayops-api", "openapi"]]),
        *maintainability_commands(),
        (
            "readiness rubrics",
            [["uv", "run", "--frozen", "python", "infra/readiness/rubrics.py", "--check"]],
        ),
        (
            "unit tests",
            [
                [
                    "uv",
                    "run",
                    "--frozen",
                    "pytest",
                    "-m",
                    "not integration",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                ]
            ],
        ),
    ]


def run_local(commands: list[tuple[str, list[list[str]]]] | None = None) -> list[Gate]:
    gates = []
    for name, steps in local_commands() if commands is None else commands:
        start = time.monotonic()
        ok, detail = True, ""
        for cmd in steps:
            env = None
            if name == "licenses" and cmd[:2] == ["uv", "sync"]:
                env = {**os.environ, "UV_PROJECT_ENVIRONMENT": LICENSES_ENV}
            # Fixed argument lists, no shell; the exit code is the gate's result.
            proc = subprocess.run(  # noqa: S603
                cmd, cwd=ROOT, capture_output=True, text=True, env=env, check=False
            )
            if proc.returncode != 0:
                ok = False
                tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
                detail = " / ".join(tail)[:300]
                break
        gates.append(Gate(name, ok, detail, round(time.monotonic() - start, 1)))
    for leftover in (".merge-ready-licenses.json", MI_JSON):
        (ROOT / leftover).unlink(missing_ok=True)
    return gates


def _gh(args: list[str]) -> object:
    # gh from PATH with fixed arguments (no shell).
    proc = subprocess.run(  # noqa: S603
        ["gh", *args],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "gh failed")
    return json.loads(proc.stdout)


def _gh_list(args: list[str]) -> list[dict[str, str]]:
    data = _gh(args)
    if not isinstance(data, list):
        raise RuntimeError(f"unexpected gh output for {args[:2]}")
    return data


def _gh_dict(args: list[str]) -> dict[str, list[dict[str, str]]]:
    data = _gh(args)
    if not isinstance(data, dict):
        raise RuntimeError(f"unexpected gh output for {args[:2]}")
    return data


def _duration(job: dict[str, str]) -> float | None:
    try:
        start = datetime.fromisoformat(job["startedAt"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(job["completedAt"].replace("Z", "+00:00"))
    except (KeyError, ValueError, AttributeError):
        return None
    return (end - start).total_seconds()


def _jobs(run_id: int) -> list[Gate]:
    data = _gh_dict(["run", "view", str(run_id), "--json", "jobs"])
    return [
        Gate(
            j["name"],
            j.get("conclusion") in ("success", "skipped"),
            j.get("conclusion") or j.get("status", ""),
            _duration(j),
        )
        for j in data["jobs"]
    ]


def read_ci(sha: str, report: Report) -> None:
    runs = _gh_list(
        [
            "run",
            "list",
            "--commit",
            sha,
            "--limit",
            "20",
            "--json",
            "databaseId,workflowName,event,status,conclusion",
        ]
    )
    seen: set[str] = set()
    for run in runs:
        key = run["workflowName"]
        if key in seen or key == "Deep gates":
            continue
        seen.add(key)
        if run["status"] != "completed":
            report.ci.append(Gate(f"{key} ({run['event']})", False, "still running"))
            continue
        report.ci += [
            Gate(f"{key}: {g.name}", g.ok, g.detail, g.seconds)
            for g in _jobs(int(run["databaseId"]))
        ]
    for needed in ("CI", "CodeQL"):
        if needed not in seen:
            report.blocking.append(f"no {needed} run for the current commit {sha[:7]} (push it)")
    deep = _gh_list(
        [
            "run",
            "list",
            "--workflow",
            "deep-gates.yml",
            "--limit",
            "10",
            "--json",
            "databaseId,status,conclusion,createdAt,headSha",
        ]
    )
    done = [r for r in deep if r["status"] == "completed"]
    if not done:
        report.blocking.append("no completed Deep gates run")
        return
    latest = done[0]
    created = datetime.fromisoformat(latest["createdAt"].replace("Z", "+00:00"))
    age = datetime.now(UTC) - created
    report.deep = [
        Gate(g.name, g.ok, g.detail, g.seconds) for g in _jobs(int(latest["databaseId"]))
    ]
    report.notes.append(
        f"Deep gates: run {latest['databaseId']} on {latest['headSha'][:7]}, "
        f"{age.total_seconds() / 3600:.1f} h old."
    )
    if age > DEEP_MAX_AGE:
        report.blocking.append("Deep gates older than 24 h: run the pre-merge workflow")
    if latest["headSha"] != sha:
        report.notes.append("The latest deep-gates run is for another commit than HEAD.")


def overdue_risks(risks: list[dict[str, object]], today: date) -> list[str]:
    """Risks whose ``review_by`` date has passed: a dated check Dependabot cannot provide
    (e.g. advisories of tools run outside uv.lock, ADR 027)."""
    late = []
    for r in risks:
        review_by = r.get("review_by")
        if isinstance(review_by, date) and review_by <= today:
            late.append(f"open risk past its review date ({review_by.isoformat()}): {r['risk']}")
    return late


def _section(title: str, gates: list[Gate]) -> list[str]:
    if not gates:
        return [f"## {title}", "", "Not run.", ""]
    lines = [f"## {title}", "", "| Gate | Result | Duration | Detail |", "|---|---|---|---|"]
    for g in gates:
        secs = f"{g.seconds:.0f} s" if g.seconds is not None else "-"
        result, detail = ("pass", "") if g.ok else ("**FAIL**", g.detail)
        lines.append(f"| {g.name} | {result} | {secs} | {detail} |")
    return [*lines, ""]


def render(report: Report, sha: str, generated: str) -> str:
    ml_items = rubrics.load(ROOT / "docs/readiness/ml-test-score.toml")
    ml = rubrics.ml_scores(ml_items)
    asvs_items = rubrics.load(ROOT / "docs/readiness/asvs-l1.toml")
    counts = rubrics.asvs_counts(asvs_items)
    applicable = len(asvs_items) - counts["n/a"]
    met = counts["met (test)"] + counts["met (review)"]
    for g in report.local + report.ci + report.deep:
        if not g.ok:
            report.blocking.append(
                f"gate failed: {g.name}" + (f" ({g.detail})" if g.detail else "")
            )
    risks = tomllib.loads((ROOT / "docs/readiness/open-risks.toml").read_text(encoding="utf-8"))
    report.blocking += overdue_risks(risks["risks"], datetime.now(UTC).date())
    verdict = "READY" if not report.blocking else "NOT READY"
    lines = [
        "# Merge readiness",
        "",
        f"Generated by `tasks.ps1 merge-ready` on {generated} for commit `{sha[:7]}`. "
        "Do not edit by hand.",
        "",
        f"## Verdict: **{verdict}**",
        "",
    ]
    if report.blocking:
        lines += ["Blocking items:", ""] + [f"- {b}" for b in report.blocking] + [""]
    lines += _section("Fast gates (local)", report.local)
    lines += _section("CI and CodeQL (current commit)", report.ci)
    lines += _section("Deep gates (latest run, nightly / pre-merge)", report.deep)
    lines += [*report.notes, ""] if report.notes else []
    lines += [
        "## Readiness rubrics",
        "",
        f"- [ML Test Score](readiness/ml-test-score.md): **{min(ml.values()):.1f}** "
        f"(data {ml['data']:.1f}, model {ml['model']:.1f}, infrastructure "
        f"{ml['infrastructure']:.1f}, monitoring {ml['monitoring']:.1f}).",
        f"- [OWASP ASVS 5.0 Level 1](readiness/asvs-l1.md): {met} of {applicable} applicable "
        f"requirements met, {counts['partial']} partial, {counts['gap']} gaps "
        f"({len(asvs_items) - applicable} not applicable).",
        "",
        "## Open risks",
        "",
        "| Risk | Mitigation | Owner action | Review by |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {r['risk']} | {r['mitigation']} | {r['action']} | {r.get('review_by', '-')} |"
        for r in risks["risks"]
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-local", action="store_true")
    parser.add_argument("--skip-ci", action="store_true")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "merge-readiness.md")
    parser.add_argument(
        "--only-maintainability",
        action="store_true",
        help="run the maintainability gates only, no report (the CI job uses this)",
    )
    args = parser.parse_args(argv)
    if args.only_maintainability:
        gates = run_local(maintainability_commands())
        for g in gates:
            print(f"{'PASS' if g.ok else 'FAIL'} {g.name} ({g.seconds} s) {g.detail}")
        return 0 if all(g.ok for g in gates) else 1
    # git from PATH with fixed arguments (no shell).
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    report = Report()
    if not args.skip_local:
        report.local = run_local()
    else:
        report.notes.append("Local fast gates skipped (--skip-local).")
    if not args.skip_ci:
        try:
            read_ci(sha, report)
        except RuntimeError as exc:
            report.blocking.append(f"could not read CI with gh: {exc}")
    else:
        report.blocking.append("CI not read (--skip-ci)")
    text = render(report, sha, datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"))
    args.out.write_text(text, encoding="utf-8", newline="\n")
    verdict = "READY" if not report.blocking else "NOT READY"
    print(f"{verdict}: {len(report.blocking)} blocking item(s) -> {args.out}")
    return 0 if verdict == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
