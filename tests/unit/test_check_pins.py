"""The CI unpinned-dependency check: passes on the repository, fails on each kind of gap."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_pins", ROOT / "infra/ci/check_pins.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_pins = _load()


def test_the_repository_passes() -> None:
    assert check_pins.main([str(ROOT)]) == 0


def test_each_gap_is_reported(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "root"\ndependencies = ["member", "requests", "httpx>=0.28"]\n'
        '[dependency-groups]\ndev = ["pytest", {include-group = "x"}]\n',
        encoding="utf-8",
    )
    member = tmp_path / "packages" / "m"
    member.mkdir(parents=True)
    (member / "pyproject.toml").write_text('[project]\nname = "member"\n', encoding="utf-8")
    svc = tmp_path / "services" / "api"
    svc.mkdir(parents=True)
    (svc / "Dockerfile").write_text("RUN pip install x\nRUN uv sync --no-dev\n", encoding="utf-8")
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(
        "steps:\n  - uses: actions/checkout@main\n  - uses: a/b\n  - uses: c/d@v1\n"
        f"  - uses: e/f@{'a' * 40}  # v2.0.0\n  - uses: ./local\n",
        encoding="utf-8",
    )
    problems = (
        check_pins.pyproject_problems(tmp_path)
        + check_pins.dockerfile_problems(tmp_path)
        + check_pins.workflow_problems(tmp_path)
    )
    text = "\n".join(problems)
    assert "requests has no version constraint" in text
    assert "pytest has no version constraint" in text
    assert "member" not in text and "httpx" not in text
    assert "pip install" in text and "without --frozen" in text
    assert "actions/checkout@main" in text and "a/b is not pinned" in text
    assert "c/d@v1 is not pinned to a commit SHA" in text  # a tag can be moved
    assert "e/f" not in text and "./local" not in text
    assert check_pins.main([str(tmp_path)]) == 1
