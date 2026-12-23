"""Dependency audit (CI security job, merge-ready): pip-audit over everything in uv.lock.

Every package installed anywhere (runtime, ``dev``, ``e2e``, ``mutation``, ``tracking``, any
extra) is in ``uv.lock``, so the audit exports the lock with ``--all-groups --all-extras`` and
first proves the export covers every locked package. Before December 2026 the export had no
``--all-groups``: uv exported only the default ``dev`` group, so 84 locked packages (the
``e2e``, ``mutation`` and ``tracking`` groups) were never audited and orjson 3.13.0 / pillow
13.0.0 got through (docs/ai-validation-log.md #72).

    python infra/ci/dependency_audit.py            # coverage check, then pip-audit
    python infra/ci/dependency_audit.py --canary   # pip-audit must fail on a known-bad pin

The canary proves the audit can still fail (tool, advisory source and flags all working): a
pip-audit that passes on ``urllib3==1.26.4`` (several published advisories) is broken.
"""

import argparse
import re
import shutil
import subprocess  # nosec B404 -- fixed uv / uvx argument lists, no shell, no user input
import sys
import tempfile
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path

PIP_AUDIT = "pip-audit==2.10.1"
CANARY_PIN = "urllib3==1.26.4"
EXPORT_FLAGS = ("--frozen", "--all-packages", "--all-groups", "--all-extras", "--no-emit-workspace")
_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", re.MULTILINE)

Runner = Callable[[Sequence[str]], int]


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def export_command(root: Path, out: Path, flags: Sequence[str] = EXPORT_FLAGS) -> list[str]:
    return ["uv", "--directory", str(root), "export", *flags, "-q", "-o", str(out)]


def audit_command(requirements: Path, *extra: str) -> list[str]:
    return ["uvx", "--from", PIP_AUDIT, "pip-audit", "--strict", "--disable-pip", *extra,
            "-r", str(requirements)]  # fmt: skip


def locked_packages(lock_text: str) -> set[str]:
    """Registry packages of uv.lock (workspace members and the virtual root excluded)."""
    lock = tomllib.loads(lock_text)
    return {
        _normalise(p["name"])
        for p in lock.get("package", [])
        if "registry" in p.get("source", {}) or "git" in p.get("source", {})
    }


def exported_packages(requirements_text: str) -> set[str]:
    return {_normalise(m) for m in _PIN.findall(requirements_text)}


def coverage_gaps(lock_text: str, requirements_text: str) -> list[str]:
    """Locked packages the export would not audit (must be empty)."""
    return sorted(locked_packages(lock_text) - exported_packages(requirements_text))


def _run(command: Sequence[str]) -> int:
    exe = shutil.which(command[0])
    if exe is None:
        raise SystemExit(f"{command[0]} not found on PATH")
    # Fixed argument lists built above (ruff S603 / bandit B603 do not apply).
    return subprocess.run([exe, *command[1:]], check=False).returncode  # noqa: S603  # nosec B603


def export(root: Path, out: Path, run: Runner = _run, flags: Sequence[str] = EXPORT_FLAGS) -> str:
    if run(export_command(root, out, flags)) != 0:
        raise SystemExit("uv export failed")
    return out.read_text(encoding="utf-8")


def audit(root: Path, run: Runner = _run) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "requirements-audit.txt"
        text = export(root, requirements, run)
        gaps = coverage_gaps((root / "uv.lock").read_text(encoding="utf-8"), text)
        if gaps:
            print(f"FAIL: {len(gaps)} locked package(s) not exported for the audit: {gaps}")
            return 1
        print(f"Auditing {len(exported_packages(text))} pinned packages (all groups, all extras)",
              flush=True)  # fmt: skip
        return run(audit_command(requirements))


def canary(run: Runner = _run) -> int:
    """0 when pip-audit fails on the known-vulnerable pin, as it must; 1 otherwise."""
    with tempfile.TemporaryDirectory() as tmp:
        requirements = Path(tmp) / "canary.txt"
        requirements.write_text(CANARY_PIN + "\n", encoding="utf-8")
        if run(audit_command(requirements, "--no-deps")) == 0:
            print(f"FAIL: pip-audit passed on {CANARY_PIN}; the audit gate cannot fail")
            return 1
    print(f"OK: pip-audit fails on {CANARY_PIN}, as it must")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--canary", action="store_true", help="pip-audit must fail on a bad pin")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args(argv)
    return canary() if args.canary else audit(args.root)


if __name__ == "__main__":
    sys.exit(main())
