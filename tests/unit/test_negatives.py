"""Scoring of the external negative sets, without any model (fake answers and cassettes)."""

import json
from pathlib import Path
from typing import Any

import pytest

from holidayops_core.evaluation import __main__ as cli
from holidayops_core.evaluation import bench, negatives
from holidayops_core.evaluation.external import ExternalEmail
from holidayops_core.extraction.extractor import Extractor, compose_source, wrap_email
from holidayops_core.extraction.llm import FakeLLMClient, LLMRequest, RecordedLLMClient

SECRET_LINE = "The AC in room 412 rattles all night"  # must never reach a report

EMAIL = ExternalEmail(
    id="ext-neg-001",
    source="tasksource/synthetic-typed-decisions",
    source_id="wf/0001",
    domain="hospitality",
    subject="Noise in room 412",
    body=f"Dear Front Desk,\n{SECRET_LINE}. I need sleep before my meeting.\nThanks, Ana Lopes",
)
NULL = {"value": None, "quote": None}


def _answer(**overrides: Any) -> str:
    answer: dict[str, Any] = {
        "category": {"value": "other", "quote": "The AC in room 412 rattles"},
        "client_name": {"value": "Ana Lopes", "quote": "Ana Lopes"},
        **dict.fromkeys(negatives.BOOKING_FIELDS, NULL),
        "health": [],
    }
    answer.update(overrides)
    return json.dumps(answer)


def _score(answer: str) -> negatives.NegativeScore:
    gold = negatives.as_gold(EMAIL, split="tasksource")
    outcome = Extractor(FakeLLMClient([answer]), bench.CAMP_REFS).run(bench.email_text(gold))
    return negatives.score_negative(gold, outcome)


def test_as_gold_wraps_with_null_fields_and_no_health() -> None:
    gold = negatives.as_gold(EMAIL, split="tasksource")
    assert gold.health == []
    assert all(gold.fields[n]["value"] is None for n in negatives.BOOKING_FIELDS)
    assert gold.subject == EMAIL.subject
    assert gold.tags == ["external", "hospitality"]
    assert negatives.as_gold(EMAIL.to_dict(), split="x").body == EMAIL.body


def test_clean_negative_scores_no_error() -> None:
    s = _score(_answer())
    assert not s.failed
    assert s.category == "other"
    assert not s.false_booking
    assert s.booking_fields == []
    assert (s.health_before_filter, s.health_after_filter, s.tasks) == (0, 0, 0)


def test_false_booking_and_booking_fields_are_counted() -> None:
    s = _score(
        _answer(
            category={"value": "new_booking", "quote": "I need sleep before my meeting"},
            adults={"value": 1, "quote": "I need sleep"},
        )
    )
    assert s.false_booking
    assert s.booking_fields == ["adults"]


def test_health_counted_before_and_after_the_filter() -> None:
    placeholder = {"kind": "allergy", "label": "none", "severity": "unknown", "traveller": None,
                   "quote": "no allergies mentioned"}  # fmt: skip
    real = {"kind": "mobility", "label": "needs rest", "severity": "unknown", "traveller": "Ana",
            "quote": "I need sleep before my meeting"}  # fmt: skip
    s = _score(_answer(health=[placeholder, real]))
    assert s.health_before_filter == 2
    # The placeholder is not in the email; the "need" is a complaint with no health term.
    assert s.health_after_filter == 0
    assert s.set_aside_reasons == ["quote_not_found", "no_health_term"]


def test_failed_extraction_is_counted_not_dropped() -> None:
    s = _score("not json")
    assert s.failed
    assert s.error
    summary = negatives.summarise_negatives([s, _score(_answer())])
    assert (summary["emails"], summary["failed"], summary["scored"]) == (2, 1, 1)
    assert summary["failed_ids"] == ["ext-neg-001"]
    assert summary["false_booking_rate"] == 0.0


def test_summary_rates_and_ids() -> None:
    clean = _score(_answer())
    wrong = _score(_answer(category={"value": "cancellation", "quote": "I need sleep"}))
    wrong.email_id = "ext-neg-002"
    summary = negatives.summarise_negatives([clean, wrong])
    assert summary["false_booking"] == 1
    assert summary["false_booking_rate"] == 0.5
    assert summary["false_booking_ids"] == ["ext-neg-002"]
    assert summary["categories"] == {"cancellation": 1, "other": 1}
    assert negatives.summarise_negatives([])["false_booking_rate"] is None


def _record(cassettes: Path, model: str, golds: list[Any], answer: str) -> None:
    by_prompt = {wrap_email(compose_source(g.subject, g.body)) for g in golds}

    def respond(request: LLMRequest) -> str:
        assert request.prompt in by_prompt
        return answer

    client = RecordedLLMClient(
        cassettes / f"{bench.slug(model)}.jsonl",
        model=model,
        record_with=FakeLLMClient(respond, model=model),
    )
    extractor = Extractor(client, bench.CAMP_REFS)
    for g in golds:
        extractor.run(bench.email_text(g))


def test_cli_external_replays_and_reports_ids_and_counts_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "negatives.json"
    data.write_text(json.dumps({"emails": [EMAIL.to_dict()]}), encoding="utf-8")
    monkeypatch.setitem(cli.EXTERNAL_SETS, "tasksource", data)
    cassettes = tmp_path / "cassettes"
    _record(cassettes, "m1", [negatives.as_gold(EMAIL, "tasksource")], _answer())

    code = cli.main(
        [
            "--offline",
            "--reports",
            str(tmp_path / "reports"),
            "external",
            "--model",
            "m1",
            "--sets",
            "tasksource",
            "--external-cassettes",
            str(cassettes),
        ]
    )
    assert code == 0
    md = (tmp_path / "reports" / "external-negatives.md").read_text(encoding="utf-8")
    js = (tmp_path / "reports" / "external-negatives.json").read_text(encoding="utf-8")
    assert "| tasksource | 1 | 0 | 0 (0.0 %)" in md
    for text in (md, js):
        assert SECRET_LINE not in text
        assert "Ana Lopes" not in text
    assert json.loads(js)["sets"]["tasksource"]["summary"]["scored"] == 1


def test_cli_external_rejects_unknown_or_missing_sets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(SystemExit, match="unknown set"):
        cli.main(["--offline", "external", "--sets", "nope"])
    monkeypatch.setitem(cli.EXTERNAL_SETS, "enron", tmp_path / "absent.json")
    monkeypatch.setitem(cli.EXTERNAL_SETS, "tasksource", tmp_path / "absent-too.json")
    with pytest.raises(SystemExit, match="no external set on disk"):
        cli.main(["--offline", "external", "--sets", "tasksource,enron"])


def test_cli_external_skips_a_missing_local_sample(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "enron.json"
    data.write_text(json.dumps({"emails": [EMAIL.to_dict()]}), encoding="utf-8")
    monkeypatch.setitem(cli.EXTERNAL_SETS, "enron", data)
    monkeypatch.setitem(cli.EXTERNAL_SETS, "tasksource", tmp_path / "absent.json")
    cassettes = tmp_path / "cassettes"
    _record(cassettes, "m1", [negatives.as_gold(EMAIL, "enron")], _answer())
    reports = tmp_path / "reports"
    args = ["--offline", "--reports", str(reports), "external", "--model", "m1"]
    assert cli.main([*args, "--external-cassettes", str(cassettes)]) == 0
    assert "skipped tasksource" in capsys.readouterr().out
    md = (reports / "external-negatives.md").read_text(encoding="utf-8")
    assert "| enron | 1 |" in md
    assert "| tasksource |" not in md


def test_false_alarms_context_window_errors_and_latency_are_summarised() -> None:
    clean = _score(_answer())
    alarm = _score(_answer())
    alarm.email_id, alarm.findings, alarm.latency_ms = "ext-neg-002", ["R018", "R019"], 4000
    clean.latency_ms = 2000
    window = negatives.NegativeScore(
        "ext-neg-003", True, "context window full (2101 >= num_ctx 2048): ...", None, False
    )
    other = negatives.NegativeScore("ext-neg-004", True, "category: invalid", None, False)
    s = negatives.summarise_negatives([clean, alarm, window, other])
    assert s["false_alarms"] == {"R015": 0, "R018": 1, "R019": 1}
    assert s["false_alarm_ids"]["R019"] == ["ext-neg-002"]
    assert s["context_window_errors"] == 1
    assert s["failed_ids"] == ["ext-neg-003", "ext-neg-004"]
    assert s["latency_ms"]["max"] == 4000
    agg = negatives.aggregate_only(s)
    assert "false_booking_ids" not in agg
    assert "false_alarm_ids" not in agg
    assert agg["failed_ids"] == ["ext-neg-003", "ext-neg-004"]  # visible errors stay


def test_false_booking_categories_set_aside_reasons_and_r022_are_summarised() -> None:
    booked = _score(
        _answer(
            category={"value": "modification", "quote": "I need sleep before my meeting"},
            dossier_reference={"value": "SO-2027-99999", "quote": "room 412"},
        )
    )
    clean = _score(_answer())
    clean.set_aside_reasons = ["no_health_term", "quote_not_found", "no_health_term"]
    assert booked.unrecognised_reference  # not a known dossier
    s = negatives.summarise_negatives([booked, clean])
    assert s["false_booking_categories"] == {"modification": 1}
    assert s["health_set_aside_by_reason"] == {"no_health_term": 2, "quote_not_found": 1}
    assert (s["unrecognised_references"], s["unrecognised_reference_ids"]) == (1, ["ext-neg-001"])
    report = negatives.negatives_report("m1", {"tasksource": (s, [booked, clean])})
    assert "ext-neg-001 (modification)" in report
    assert "Categories of the false bookings: {'modification': 1}" in report
    assert "unrecognised_reference_ids" not in negatives.aggregate_only(s)


def test_cli_writes_aggregates_only_for_local_only_sets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "enron.json"
    data.write_text(json.dumps({"emails": [EMAIL.to_dict()]}), encoding="utf-8")
    monkeypatch.setitem(cli.EXTERNAL_SETS, "enron", data)
    cassettes = tmp_path / "cassettes"
    _record(cassettes, "m1", [negatives.as_gold(EMAIL, "enron")], _answer())
    reports = tmp_path / "reports"
    args = ["--offline", "--reports", str(reports), "external", "--model", "m1", "--sets", "enron"]
    assert cli.main([*args, "--external-cassettes", str(cassettes)]) == 0
    md = (reports / "external-negatives.md").read_text(encoding="utf-8")
    js = json.loads((reports / "external-negatives.json").read_text(encoding="utf-8"))
    assert "## enron (local only: aggregates)" in md
    assert "False booking:" not in md.split("## enron")[1]
    assert "emails" not in js["sets"]["enron"]  # no per-email rows
    assert "false_alarm_ids" not in js["sets"]["enron"]["summary"]
    assert js["sets"]["enron"]["summary"]["scored"] == 1
