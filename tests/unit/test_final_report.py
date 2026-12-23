"""Final benchmark report: bootstrap intervals, error types, calibration plot, CLI."""

import json
from pathlib import Path
from typing import Any

import pytest

from holidayops_core.evaluation import __main__ as cli
from holidayops_core.evaluation import bench, final
from holidayops_core.extraction.extractor import Extractor
from holidayops_core.extraction.llm import FakeLLMClient, LLMRequest, RecordedLLMClient
from holidayops_core.synthetic import fixtures
from holidayops_core.synthetic.emails import GoldEmail


def test_bootstrap_interval_contains_the_ratio_and_is_reproducible() -> None:
    pairs = [(1, 1)] * 30 + [(0, 1)] * 10
    lo, hi = final.bootstrap_ci(pairs) or (0, 0)
    assert lo < 0.75 < hi and lo > 0.5 and hi < 0.95
    assert final.bootstrap_ci(pairs) == (lo, hi)
    assert final.bootstrap_ci([(1, 1)] * 5) == (1.0, 1.0)
    assert final.bootstrap_ci([]) is None and final.bootstrap_ci([(0, 0)]) is None
    assert final.ratio([(1, 2), (1, 2)]) == 0.5 and final.ratio([]) is None


def test_error_kinds() -> None:
    assert final.error_kind("adults", 2, 2, failed=False) is None
    assert final.error_kind("adults", None, 2, failed=False) == "omission"
    assert final.error_kind("adults", 2, None, failed=False) == "hallucination"
    assert final.error_kind("adults", 3, 2, failed=False) == "wrong"
    assert final.error_kind("adults", 2, 2, failed=True) == "failed"


def test_calibration_svg_is_well_formed() -> None:
    rows: list[dict[str, Any]] = [
        {"low": 1.0, "high": 1.0, "fields": 10, "accuracy": 0.9},
        {"low": 0.85, "high": 1.0, "fields": 3, "accuracy": 0.66},
        {"low": 0.0, "high": 0.5, "fields": 0, "accuracy": None},
    ]
    svg = final.calibration_svg({"m<1>": rows, "m2": rows[:1]})
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert "m&lt;1&gt;" in svg and "n=10" in svg and svg.count("<polyline") == 1


def _answer(gold: GoldEmail, wrong_adults: bool) -> str:
    fields: dict[str, Any] = {}
    for name, f in gold.fields.items():
        fields[name] = {"value": f["value"], "quote": f["quote"]}
    if wrong_adults:
        fields["adults"] = {"value": None, "quote": None}
    fields["health"] = [dict(h) for h in gold.health]
    return json.dumps(fields)


def _record(cassettes: Path, model: str, golds: list[GoldEmail]) -> None:
    answers = {bench.email_text(g).body: _answer(g, i == 0) for i, g in enumerate(golds)}

    def respond(request: LLMRequest) -> str:
        return next(a for body, a in answers.items() if body in request.prompt)

    client = RecordedLLMClient(
        cassettes / f"{bench.slug(model)}.jsonl", model=model,
        record_with=FakeLLMClient(respond, model=model),
    )  # fmt: skip
    extractor = Extractor(client, bench.CAMP_REFS)
    for g in golds:
        extractor.run(bench.email_text(g))


def test_cli_final_writes_report_json_and_plot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    golds = fixtures.generated_split("dev")[:3]
    monkeypatch.setattr(cli, "_splits", lambda names, limit, ood: {"dev": golds})
    cassettes = tmp_path / "cassettes"
    _record(cassettes, "m1", golds)
    reports = tmp_path / "reports"
    args = ["--offline", "--cassettes", str(cassettes), "--reports", str(reports), "final",
            "--models", "m1", "--examples", "2"]  # fmt: skip
    assert cli.main(args) == 0
    md = (reports / "final-benchmark.md").read_text(encoding="utf-8")
    data = json.loads((reports / "final-benchmark.json").read_text(encoding="utf-8"))
    assert (reports / "calibration.svg").read_text(encoding="utf-8").startswith("<svg")
    assert "Selected model: `m1`" in md
    errors = data["models"]["m1"]["dev"]["errors"]["adults"]
    if golds[0].fields["adults"]["value"] is not None:
        assert errors["omission"] == 1
        assert f"| {golds[0].id} | adults | omission |" in md
    assert "## Calibration" in md and "![Calibration plot](calibration.svg)" in md
