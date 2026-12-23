"""Dependency audit gate: every locked package is audited, and the audit can fail.

Regression for docs/ai-validation-log.md #72: ``uv export`` without ``--all-groups`` exported
only the default ``dev`` group, so the ``e2e``, ``mutation`` and ``tracking`` groups (84 locked
packages, orjson 3.13.0 and pillow 13.0.0 among them) were never given to pip-audit.
"""

import importlib.util
import tomllib
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
OLD_FLAGS = ("--frozen", "--all-packages", "--no-emit-workspace")


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "dependency_audit", ROOT / "infra/ci/dependency_audit.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = _load()

LOCK = """
version = 1
[[package]]
name = "holidayops"
version = "0.1.0"
source = { virtual = "." }
[[package]]
name = "holidayops-core"
version = "0.1.0"
source = { editable = "packages/holidayops_core" }
[[package]]
name = "httpx"
version = "0.28.1"
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "Python_Slugify"
version = "9.2.1"
source = { registry = "https://pypi.org/simple" }
"""


def test_export_covers_every_group_and_extra() -> None:
    command = audit.export_command(ROOT, Path("out.txt"))
    assert "--all-groups" in command and "--all-extras" in command
    assert "--frozen" in command and "--no-emit-workspace" in command


def test_a_package_only_in_a_non_default_group_is_reported() -> None:
    # httpx (runtime) exported, python-slugify (e2e group only) missing: the old bug.
    assert audit.coverage_gaps(LOCK, "httpx==0.28.1 \\\n    --hash=sha256:ab\n") == [
        "python-slugify"
    ]
    full = "httpx==0.28.1 \\\npython-slugify==9.2.1 \\\n"
    assert audit.coverage_gaps(LOCK, full) == []


def test_workspace_members_and_virtual_root_are_not_expected_in_the_export() -> None:
    assert audit.locked_packages(LOCK) == {"httpx", "python-slugify"}


def test_real_lock_is_fully_covered_now_and_was_not_before(tmp_path: Path) -> None:
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    now = audit.export(ROOT, tmp_path / "now.txt")
    assert audit.coverage_gaps(lock, now) == []
    before = audit.export(ROOT, tmp_path / "before.txt", flags=OLD_FLAGS)
    gaps = audit.coverage_gaps(lock, before)
    assert {"playwright", "mutmut", "mlflow-skinny"} <= set(gaps)


def _fake(codes: dict[str, int], export_text: str, calls: list[list[str]]) -> object:
    def run(command: Sequence[str]) -> int:
        calls.append(list(command))
        if "export" in command:
            Path(command[command.index("-o") + 1]).write_text(export_text, encoding="utf-8")
            return 0
        return codes["pip-audit"]

    return run


def test_audit_stops_before_pip_audit_when_a_group_is_missing(tmp_path: Path) -> None:
    (tmp_path / "uv.lock").write_text(LOCK, encoding="utf-8")
    calls: list[list[str]] = []
    assert audit.audit(tmp_path, _fake({"pip-audit": 0}, "httpx==0.28.1\n", calls)) == 1
    assert not any("pip-audit" in c for c in calls)


@pytest.mark.parametrize("pip_audit_code", [0, 1])
def test_audit_returns_the_pip_audit_verdict(tmp_path: Path, pip_audit_code: int) -> None:
    (tmp_path / "uv.lock").write_text(LOCK, encoding="utf-8")
    calls: list[list[str]] = []
    full = "httpx==0.28.1\npython-slugify==9.2.1\n"
    assert (
        audit.audit(tmp_path, _fake({"pip-audit": pip_audit_code}, full, calls)) == pip_audit_code
    )
    assert "--strict" in calls[-1]


@pytest.mark.parametrize(("pip_audit_code", "expected"), [(1, 0), (0, 1)])
def test_canary_requires_pip_audit_to_fail_on_the_known_bad_pin(
    pip_audit_code: int, expected: int
) -> None:
    calls: list[list[str]] = []
    assert audit.canary(_fake({"pip-audit": pip_audit_code}, "", calls)) == expected
    assert "--no-deps" in calls[0]


def test_tracking_group_keeps_full_mlflow_and_trackio_out_of_the_lock() -> None:
    """ADR 027: they pull pillow / orjson with unfixed advisories; they run isolated instead."""
    groups = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "dependency-groups"
    ]
    names = {dep.split(">")[0].split("=")[0].split("[")[0] for dep in groups["tracking"]}
    assert "mlflow-skinny" in names
    assert not names & {"mlflow", "trackio"}
