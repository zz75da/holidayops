"""Unpinned-dependency check (CI security job).

Fails when:
1. a dependency in a workspace ``pyproject.toml`` has no version constraint (workspace
   members excepted): every package must state at least a tested lower bound;
2. a Dockerfile installs Python packages without the lock (``uv sync`` without ``--frozen``,
   or any ``pip install``);
3. a GitHub Actions step is not pinned to a full commit SHA (``@<40 hex>``; the release tag
   goes in a comment). Tags and branches can be moved to other code; a SHA cannot.

Exact versions come from ``uv.lock`` (hashed), kept in step by ``uv lock --check``.
Actions are pinned to commit SHAs (OpenSSF Scorecard "Pinned-Dependencies").

    python infra/ci/check_pins.py [repo root]
"""

import re
import sys
import tomllib
from pathlib import Path

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)$")
_USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)")
_SHA = re.compile(r"[0-9a-f]{40}")


def _members(root: Path) -> set[str]:
    names = set()
    for path in [root / "pyproject.toml", *root.glob("packages/*/pyproject.toml"),
                 *root.glob("services/*/pyproject.toml")]:  # fmt: skip
        if path.exists():
            names.add(tomllib.loads(path.read_text(encoding="utf-8"))["project"]["name"])
    return names


def pyproject_problems(root: Path) -> list[str]:
    members = _members(root)
    problems = []
    for path in [root / "pyproject.toml", *root.glob("packages/*/pyproject.toml"),
                 *root.glob("services/*/pyproject.toml")]:  # fmt: skip
        if not path.exists():
            continue
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        deps = list(data.get("project", {}).get("dependencies", []))
        for group in data.get("dependency-groups", {}).values():
            deps += [d for d in group if isinstance(d, str)]
        for dep in deps:
            match = _NAME.match(dep.split(";")[0])
            if match is None:
                problems.append(f"{path}: cannot parse {dep!r}")
                continue
            name, _, spec = match.groups()
            if name not in members and not spec.strip():
                problems.append(f"{path}: {name} has no version constraint")
    return problems


def dockerfile_problems(root: Path) -> list[str]:
    problems = []
    for path in root.glob("services/*/Dockerfile*"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bpip install\b", line):
                problems.append(f"{path}:{n}: pip install bypasses uv.lock")
            if re.search(r"\buv sync\b", line) and "--frozen" not in line:
                problems.append(f"{path}:{n}: uv sync without --frozen")
    return problems


def workflow_problems(root: Path) -> list[str]:
    problems = []
    for path in root.glob(".github/workflows/*.y*ml"):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = _USES.match(line)
            if not match:
                continue
            action = match.group(1)
            if action.startswith(("./", "docker://")):
                continue
            ref = action.partition("@")[2]
            if not _SHA.fullmatch(ref):
                problems.append(f"{path}:{n}: action {action} is not pinned to a commit SHA")
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path(".")
    problems = pyproject_problems(root) + dockerfile_problems(root) + workflow_problems(root)
    for p in problems:
        print(p)
    print("unpinned dependencies: none" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
