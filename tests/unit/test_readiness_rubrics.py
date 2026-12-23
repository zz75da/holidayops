"""Readiness rubrics: evidence must resolve, and the committed Markdown must be current."""

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("rubrics", ROOT / "infra/readiness/rubrics.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rubrics = _load()


def test_committed_rubrics_resolve_and_are_current() -> None:
    assert rubrics.problems() == []


def test_evidence_resolution(tmp_path: Path) -> None:
    (tmp_path / "t.py").write_text("def test_real() -> None:\n    x = 'some literal'\n", "utf-8")
    assert rubrics.resolve("t.py", tmp_path)
    assert rubrics.resolve("t.py::test_real", tmp_path)
    assert rubrics.resolve("t.py::some literal", tmp_path)
    assert not rubrics.resolve("t.py::test_missing", tmp_path)
    assert not rubrics.resolve("absent.py", tmp_path)


def test_missing_evidence_scores_zero_and_is_shown(tmp_path: Path) -> None:
    (tmp_path / "r.toml").write_text(
        '[[items]]\nsection = "data"\nid = "D1"\ntitle = "t"\nstatus = "automated"\n'
        'evidence = ["nowhere.py::test_x"]\n',
        encoding="utf-8",
    )
    items = rubrics.load(tmp_path / "r.toml", tmp_path)
    assert items[0].missing == ["nowhere.py::test_x"]
    assert rubrics.ml_points(items[0]) == 0.0
    assert "evidence missing" in rubrics.render_ml(items, "")
    assert rubrics.asvs_counts(items)["gap"] == 1


def test_final_ml_score_is_the_minimum_section() -> None:
    items = rubrics.load(ROOT / "docs/readiness/ml-test-score.toml")
    scores = rubrics.ml_scores(items)
    assert set(scores) == set(rubrics.ML_SECTIONS)
    assert f"= {min(scores.values()):.1f}.**" in rubrics.render_ml(items, "")


def test_asvs_lists_all_70_level_1_requirements_once() -> None:
    items = rubrics.load(ROOT / "docs/readiness/asvs-l1.toml")
    ids = [i.id for i in items]
    assert len(ids) == 70 and len(set(ids)) == 70
    assert all(i.status in rubrics.ASVS_STATES for i in items)
    assert all(i.note for i in items if i.status in ("n/a", "partial", "gap"))
