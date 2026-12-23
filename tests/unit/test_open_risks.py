"""Open risks with a review date block merge-ready once the date has passed."""

import importlib.util
import tomllib
from datetime import date
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "merge_ready", ROOT / "infra/readiness/merge_ready.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


merge_ready = _load()


def test_a_risk_past_its_review_date_blocks_and_one_without_a_date_never_does() -> None:
    risks = [
        {"risk": "tools outside the lock", "review_by": date(2027, 1, 22)},
        {"risk": "no monitoring"},
    ]
    assert merge_ready.overdue_risks(risks, date(2027, 1, 21)) == []
    late = merge_ready.overdue_risks(risks, date(2027, 1, 22))
    assert late == ["open risk past its review date (2027-01-22): tools outside the lock"]


def test_the_isolated_tracking_tools_risk_carries_a_review_date() -> None:
    risks = tomllib.loads((ROOT / "docs/readiness/open-risks.toml").read_text(encoding="utf-8"))
    dated = [r for r in risks["risks"] if "outside uv.lock" in r["risk"]]
    assert len(dated) == 1
    assert isinstance(dated[0]["review_by"], date)
    assert "orjson" in dated[0]["risk"] and "pillow" in dated[0]["risk"]
