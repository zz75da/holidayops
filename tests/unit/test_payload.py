"""Extraction payload for the API and the Requests screen."""

import json

from holidayops_core.domain.enums import Department, HealthKind, Severity, TaskPriority, TaskStatus
from holidayops_core.extraction.injection import TAINTED
from holidayops_core.extraction.payload import (
    PAYLOAD_VERSION,
    missing_category,
    request_payload,
    tainted_fields,
    uncleared_blockers,
)
from holidayops_core.extraction.schema import (
    DiscardedHealthItem,
    ExtractionResult,
    FieldResult,
    HealthItemResult,
)
from holidayops_core.rules.engine import Finding, FindingLevel, ProposedTask, RulesOutcome


def _payload() -> dict[str, object]:
    result = ExtractionResult(
        model="m",
        fields={
            "adults": FieldResult(value=2, quote="2 adults", start=3, end=11, confidence=1.0),
            "category": FieldResult(
                value="cancellation", quote="cancel", confidence=0.0, issues=[TAINTED]
            ),
        },
        health=[
            HealthItemResult(
                kind=HealthKind.ALLERGY, label="nuts", severity=Severity.SEVERE, quote="nut allergy"
            )
        ],
        discarded_health=[
            DiscardedHealthItem(
                kind=HealthKind.ALLERGY,
                label="x",
                severity=Severity.UNKNOWN,
                quote="none",
                reason="placeholder",
            )
        ],
        injection_spans=[(20, 40)],
    )
    rules = RulesOutcome(
        findings=[
            Finding("R015", FindingLevel.BLOCKER, "AI text", clear_requires_reason=True),
            Finding("R007", FindingLevel.WARNING, "dates", field="check_in"),
        ],
        tasks=[
            ProposedTask(
                Department.FNB,
                "KOP",
                "Dietary check",
                TaskPriority.HIGH,
                contains_health_ref=True,
                status=TaskStatus.PENDING_GUEST_CONFIRMATION,
                notes=("EU-8",),
            )
        ],
    )
    return request_payload(result, rules)


def test_payload_is_json_and_keeps_task_notes_out() -> None:
    payload = _payload()
    text = json.dumps(payload)
    assert payload["payload_version"] == PAYLOAD_VERSION
    assert payload["injection_spans"] == [[20, 40]]
    assert payload["needs_confirmation"] is True
    assert payload["tasks"] == [
        {
            "department": "fnb",
            "camp_code": "KOP",
            "title": "Dietary check",
            "priority": "high",
            "status": "pending_guest_confirmation",
        }
    ]
    assert "EU-8" not in text  # health notes of tasks never leave the core here
    fields = payload["fields"]
    assert isinstance(fields, dict) and fields["adults"]["start"] == 3
    assert isinstance(payload["discarded_health"], list)
    assert payload["discarded_health"][0]["reason"] == "placeholder"


def test_blockers_clearances_and_taint() -> None:
    payload = _payload()
    assert uncleared_blockers(payload) == ["R015"]
    assert uncleared_blockers({**payload, "clearances": {"R015": {"reason": "checked"}}}) == []
    assert uncleared_blockers({"findings": "bad"}) == []
    assert uncleared_blockers({"findings": [{"level": "blocker"}, 3]}) == []
    assert tainted_fields(payload) == ["category"]
    assert tainted_fields({"fields": []}) == []


def test_missing_category_only_when_no_value_and_no_choice() -> None:
    assert missing_category(_payload()) is False  # the model gave one
    empty = {"fields": {"category": {"value": None, "quote": None}}}
    assert missing_category(empty) is True
    assert missing_category({"fields": {}}) is True
    assert missing_category({**empty, "corrections": {"category": {"to": "other"}}}) is False
    assert missing_category({}) is False  # no extraction payload: explicit category
    assert missing_category({"fields": "bad"}) is False
