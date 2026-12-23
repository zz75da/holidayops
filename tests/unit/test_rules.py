"""Rules engine: findings, priority and proposed tasks; never an automatic approval."""

from datetime import date
from typing import Any

import pytest

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.domain.enums import Department, HealthKind, Severity, TaskPriority
from holidayops_core.extraction.alignment import MatchKind
from holidayops_core.extraction.schema import ExtractionResult, FieldResult, HealthItemResult
from holidayops_core.rules.engine import CampInfo, FindingLevel, evaluate

TODAY = date(2027, 1, 10)
CAMP_INFO = {
    c.code: CampInfo(c.code, c.name, c.closures_between(date(2027, 1, 1), date(2028, 12, 31)))
    for c in CAMPS
}
CLEAN_SOURCE = "We would like to book at Southern Cross Kookaburra Point Resort."


def _f(value: Any, confidence: float = 1.0, issues: list[str] | None = None) -> FieldResult:
    return FieldResult(
        value=value,
        quote=str(value),
        start=0,
        end=1,
        match=MatchKind.EXACT,
        score=1.0,
        confidence=confidence,
        issues=issues or [],
    )


def _result(health: list[HealthItemResult] | None = None, **fields: Any) -> ExtractionResult:
    base: dict[str, Any] = {
        "category": "new_booking",
        "camp_code": "KOP",
        "check_in": "2027-03-12",
        "check_out": "2027-03-16",
        "adults": 2,
    }
    base.update(fields)
    return ExtractionResult(
        model="fake",
        fields={
            k: v if isinstance(v, FieldResult) else _f(v) for k, v in base.items() if v is not None
        },
        health=health or [],
    )


def _health(
    kind: HealthKind, severity: Severity, span: tuple[int, int] | None = None
) -> HealthItemResult:
    start, end = span if span is not None else (None, None)
    return HealthItemResult(
        kind=kind,
        label="x",
        severity=severity,
        quote="x",
        match=MatchKind.EXACT,
        confidence=1.0,
        start=start,
        end=end,
    )


def test_clean_booking_still_requires_review() -> None:
    out = evaluate(_result(), CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert out.findings == []
    assert out.requires_review is True
    assert out.priority is TaskPriority.NORMAL
    assert out.tasks == []


def test_failed_extraction_is_a_blocker() -> None:
    result = ExtractionResult(model="fake", ok=False, error="invalid JSON")
    out = evaluate(result, CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert out.codes() == ["R000"]
    assert out.blockers


def test_unsupported_value_is_a_blocker_and_low_confidence_a_warning() -> None:
    result = _result(
        camp_code=_f("KOP", 0.0, ["quote_not_found"]),
        adults=_f(2, 0.5, ["value_not_in_quote"]),
        check_in=_f("2027-03-12", 0.7),
    )
    out = evaluate(result, CLEAN_SOURCE, CAMP_INFO, TODAY)
    levels = {(f.code, f.field): f.level for f in out.findings}
    assert levels[("R001", "camp_code")] is FindingLevel.BLOCKER
    assert levels[("R002", "adults")] is FindingLevel.WARNING
    assert levels[("R002", "check_in")] is FindingLevel.WARNING


def test_missing_booking_fields_are_warned() -> None:
    out = evaluate(_result(camp_code=None, adults=None), CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert sorted(f.field or "" for f in out.findings if f.code == "R003") == [
        "adults",
        "camp_code",
    ]


def test_change_without_reference_or_dates_is_warned() -> None:
    result = _result(category="modification", check_in=None, check_out=None)
    out = evaluate(result, CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert "R007" in out.codes()
    assert not out.inquiry_only


@pytest.mark.parametrize("category", ["modification", "cancellation"])
def test_cancellation_or_date_change_without_reference_is_an_inquiry(category: str) -> None:
    out = evaluate(_result(category=category), CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert "R016" in out.codes() and "R007" not in out.codes()
    assert out.inquiry_only and out.needs_confirmation


def test_cancellation_is_high_priority() -> None:
    result = _result(category="cancellation", dossier_reference="SO-2027-00042")
    out = evaluate(result, CLEAN_SOURCE, CAMP_INFO, TODAY, references={"SO-2027-00042"})
    assert out.priority is TaskPriority.HIGH
    assert "R007" not in out.codes()


@pytest.mark.parametrize(
    ("check_in", "check_out", "code"),
    [
        ("2027-03-16", "2027-03-12", "R004"),
        ("2027-03-12", "2027-03-12", "R004"),
        ("2026-12-01", "2026-12-05", "R005"),
        ("2027-01-11", "2027-01-14", "R012"),
        ("2027-03-01", "2027-04-15", "R011"),
    ],
)
def test_date_rules(check_in: str, check_out: str, code: str) -> None:
    out = evaluate(_result(check_in=check_in, check_out=check_out), CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert code in out.codes()


def test_short_lead_time_raises_priority() -> None:
    out = evaluate(
        _result(check_in="2027-01-11", check_out="2027-01-13"), CLEAN_SOURCE, CAMP_INFO, TODAY
    )
    assert out.priority is TaskPriority.HIGH


def test_closed_camp_is_a_blocker() -> None:
    result = _result(camp_code="RIV", check_in="2027-03-13", check_out="2027-03-17")
    out = evaluate(result, CLEAN_SOURCE, CAMP_INFO, TODAY)
    closed = [f for f in out.findings if f.code == "R006"]
    assert closed
    assert closed[0].level is FindingLevel.BLOCKER
    assert "2 requested night(s)" in closed[0].message  # 15 and 16 March


def test_unparseable_dates_are_ignored_by_date_rules() -> None:
    out = evaluate(_result(check_in="soon", check_out=42), CLEAN_SOURCE, CAMP_INFO, TODAY)
    assert not {"R004", "R005", "R006"} & set(out.codes())


def test_health_mention_without_extracted_item_is_a_blocker() -> None:
    out = evaluate(_result(), "Our son is allergic to nuts.", CAMP_INFO, TODAY)
    assert "R009" in out.codes()
    # Negations are flagged too: recall over precision for health data.
    out = evaluate(_result(), "No allergies in our group.", CAMP_INFO, TODAY)
    assert "R009" in out.codes()


def test_severe_allergy_creates_a_critical_fnb_task_without_details() -> None:
    source = "peanut allergy"
    item = _health(HealthKind.ALLERGY, Severity.ANAPHYLACTIC, span=(0, len(source)))
    result = _result(health=[item], children=1)
    out = evaluate(result, source, CAMP_INFO, TODAY)
    assert out.priority is TaskPriority.CRITICAL
    fnb = [t for t in out.tasks if t.department is Department.FNB]
    assert len(fnb) == 1
    assert fnb[0].contains_health_ref is True
    assert "peanut" not in fnb[0].title.lower()
    assert any(t.department is Department.ACTIVITIES for t in out.tasks)
    assert "R009" not in out.codes()


def test_mild_intolerance_is_high_and_mobility_goes_to_housekeeping() -> None:
    result = _result(
        health=[
            _health(HealthKind.INTOLERANCE, Severity.MILD),
            _health(HealthKind.MOBILITY, Severity.UNKNOWN),
        ]
    )
    out = evaluate(result, "lactose, wheelchair", CAMP_INFO, TODAY)
    assert out.priority is TaskPriority.HIGH
    departments = {t.department for t in out.tasks}
    assert departments == {Department.FNB, Department.HOUSEKEEPING}


def test_no_tasks_without_a_known_camp() -> None:
    result = _result(camp_code=None, health=[_health(HealthKind.ALLERGY, Severity.SEVERE)])
    assert evaluate(result, "allergy", CAMP_INFO, TODAY).tasks == []


def test_priority_never_goes_down() -> None:
    result = _result(
        category="cancellation",
        dossier_reference="SO-2027-00001",
        health=[_health(HealthKind.ALLERGY, Severity.SEVERE)],
    )
    out = evaluate(result, "allergy", CAMP_INFO, TODAY)
    assert out.priority is TaskPriority.CRITICAL
