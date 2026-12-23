"""The extraction payload a request carries to the API, and what the Requests screen reads.

One JSON-serialisable dict per email: the grounded fields (value, quote, offsets, confidence,
issues), the injection spans, the rule findings, the proposed tasks (titles only: their
health notes stay out), the confirmation state and the health items. The API moves the
``health`` and ``discarded_health`` keys to ``ops.request_health`` (health data, never in the
JSON the back-office role can read); everything else stays in ``ops.request.extraction``.
"""

from collections.abc import Mapping
from typing import Any

from holidayops_core.extraction.canonical import CANONICAL_TEXT_VERSION
from holidayops_core.extraction.injection import TAINTED
from holidayops_core.extraction.schema import ExtractionResult
from holidayops_core.rules.engine import FindingLevel, RulesOutcome

PAYLOAD_VERSION = 1


def request_payload(result: ExtractionResult, rules: RulesOutcome) -> dict[str, Any]:
    return {
        "payload_version": PAYLOAD_VERSION,
        # Offsets below refer to the canonical email text of this version (ADR 026).
        "text_version": CANONICAL_TEXT_VERSION,
        "model": result.model,
        "ok": result.ok,
        "error": result.error,
        "fields": {n: f.model_dump(mode="json") for n, f in result.fields.items()},
        "injection_spans": [list(s) for s in result.injection_spans],
        "findings": [
            {
                "code": f.code,
                "level": f.level.value,
                "message": f.message,
                "field": f.field,
                "clear_requires_reason": f.clear_requires_reason,
            }
            for f in rules.findings
        ],
        "tasks": [
            {
                "department": t.department.value,
                "camp_code": t.camp_code,
                "title": t.title,
                "priority": t.priority.value,
                "status": t.status.value,
            }
            for t in rules.tasks
        ],
        "needs_confirmation": rules.needs_confirmation,
        "inquiry_only": rules.inquiry_only,
        "health": [h.model_dump(mode="json") for h in result.health],
        "discarded_health": [h.model_dump(mode="json") for h in result.discarded_health],
    }


def blockers(extraction: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Blocker findings stored in a payload (malformed entries ignored)."""
    findings = extraction.get("findings")
    if not isinstance(findings, list):
        return []
    return [
        f
        for f in findings
        if isinstance(f, dict) and f.get("level") == FindingLevel.BLOCKER.value and f.get("code")
    ]


def uncleared_blockers(extraction: Mapping[str, Any]) -> list[str]:
    """Codes of the blockers no reviewer has cleared yet (see ``clearances``)."""
    cleared = extraction.get("clearances")
    done = set(cleared) if isinstance(cleared, dict) else set()
    return sorted({str(f["code"]) for f in blockers(extraction)} - done)


def missing_category(extraction: Mapping[str, Any]) -> bool:
    """True when the model gave no category and no reviewer has chosen one yet.

    Category is advisory: prefilled when the model gave one, otherwise the reviewer must choose
    before validating. ``ops.request.category`` is NOT NULL, so the column alone cannot tell; a
    request created without an extraction payload (no ``fields``) carries an explicit category.
    """
    fields = extraction.get("fields")
    if not isinstance(fields, dict):
        return False
    entry = fields.get("category")
    given = isinstance(entry, dict) and entry.get("value") not in (None, "")
    corrections = extraction.get("corrections")
    chosen = isinstance(corrections, dict) and "category" in corrections
    return not given and not chosen


def tainted_fields(extraction: Mapping[str, Any]) -> list[str]:
    fields = extraction.get("fields")
    if not isinstance(fields, dict):
        return []
    return sorted(
        n for n, f in fields.items() if isinstance(f, dict) and TAINTED in (f.get("issues") or [])
    )
