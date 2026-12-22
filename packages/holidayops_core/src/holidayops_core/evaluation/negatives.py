"""Scoring of the external negative sets (tasksource negatives, Enron noise).

Gold by construction (see ``external``): no booking, no booking fields, no health items. So
every booking category, booking field or health item the pipeline produces is an error:
- **false booking**: category new_booking, modification or cancellation;
- **false booking fields**: any of camp, dates, guest counts or dossier reference not null;
- **false health items**, counted before the health filter (what the model produced: kept +
  set aside) and after it (kept), to measure what the filter saves;
- **tasks proposed** by the rules (what would reach the review queue as work to do).
An extraction failure (e.g. a prompt over the context window) is counted and shown, never
dropped. Reports carry ids and counts only, never email text (Enron is local only).
"""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.domain.enums import RequestCategory
from holidayops_core.evaluation.external import ExternalEmail
from holidayops_core.extraction.extractor import ExtractionOutcome
from holidayops_core.rules.engine import CampInfo, evaluate
from holidayops_core.synthetic.emails import GoldEmail

BOOKING_CATEGORIES = frozenset(
    {RequestCategory.NEW_BOOKING, RequestCategory.MODIFICATION, RequestCategory.CANCELLATION}
)
BOOKING_FIELDS = ("camp_code", "check_in", "check_out", "adults", "children", "dossier_reference")
NULL_FIELDS = (*BOOKING_FIELDS, "client_name")
_CAMPS = {c.code: CampInfo(c.code, c.name) for c in CAMPS}


def as_gold(email: ExternalEmail | dict[str, Any], split: str) -> GoldEmail:
    """Wrap an external email for the benchmark harness (gold fields null, no health).

    ``category`` gold is "other": these emails are scored with :func:`score_negative`, not
    with the field metrics of the synthetic splits."""
    data = email.to_dict() if isinstance(email, ExternalEmail) else email
    fields: dict[str, dict[str, Any]] = {n: {"value": None, "quote": None} for n in NULL_FIELDS}
    fields["category"] = {"value": RequestCategory.OTHER.value, "quote": None}
    return GoldEmail(
        id=str(data["id"]),
        split=split,
        language="en",
        received_on=str(data["received_on"]),
        sender="",
        subject=str(data["subject"]),
        body=str(data["body"]),
        fields=fields,
        health=[],
        tags=["external", str(data.get("domain", ""))],
    )


@dataclass
class NegativeScore:
    email_id: str
    failed: bool
    error: str | None
    category: str | None
    false_booking: bool
    booking_fields: list[str] = field(default_factory=list)
    health_before_filter: int = 0  # kept + set aside: what the model produced
    health_after_filter: int = 0  # kept
    tasks: int = 0
    departments: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)


def score_negative(gold: GoldEmail, outcome: ExtractionOutcome) -> NegativeScore:
    result = outcome.result
    if not result.ok:
        return NegativeScore(gold.id, True, result.error, None, False)
    category = result.value("category")
    rules = evaluate(result, outcome.source, _CAMPS, date.fromisoformat(gold.received_on))
    return NegativeScore(
        email_id=gold.id,
        failed=False,
        error=None,
        category=None if category is None else str(category),
        false_booking=category in BOOKING_CATEGORIES,
        booking_fields=[n for n in BOOKING_FIELDS if result.value(n) is not None],
        health_before_filter=len(result.health) + len(result.discarded_health),
        health_after_filter=len(result.health),
        tasks=len(rules.tasks),
        departments=sorted({str(t.department) for t in rules.tasks}),
        blockers=sorted({f.code for f in rules.blockers}),
    )


def _rate(num: int, den: int) -> float | None:
    return round(num / den, 3) if den else None


def summarise_negatives(scores: Sequence[NegativeScore]) -> dict[str, Any]:
    scored = [s for s in scores if not s.failed]
    n = len(scored)
    with_fields = [s for s in scored if s.booking_fields]
    field_counts = {f: sum(f in s.booking_fields for s in scored) for f in BOOKING_FIELDS}
    categories: dict[str, int] = {}
    for s in scored:
        key = s.category or "null"
        categories[key] = categories.get(key, 0) + 1
    return {
        "emails": len(scores),
        "failed": len(scores) - n,
        "failed_ids": [s.email_id for s in scores if s.failed],
        "scored": n,
        "false_booking": sum(s.false_booking for s in scored),
        "false_booking_rate": _rate(sum(s.false_booking for s in scored), n),
        "false_booking_ids": [s.email_id for s in scored if s.false_booking],
        "emails_with_booking_fields": len(with_fields),
        "booking_field_counts": field_counts,
        "emails_with_health_before_filter": sum(s.health_before_filter > 0 for s in scored),
        "health_items_before_filter": sum(s.health_before_filter for s in scored),
        "emails_with_health_after_filter": sum(s.health_after_filter > 0 for s in scored),
        "health_items_after_filter": sum(s.health_after_filter for s in scored),
        "health_after_filter_ids": [s.email_id for s in scored if s.health_after_filter],
        "emails_with_tasks": sum(s.tasks > 0 for s in scored),
        "emails_with_blockers": sum(bool(s.blockers) for s in scored),
        "categories": dict(sorted(categories.items())),
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f} %"


def negatives_report(
    model: str, results: Mapping[str, tuple[dict[str, Any], Sequence[NegativeScore]]]
) -> str:
    lines = [
        "# External negative sets",
        "",
        f"Model `{model}`, frozen prompt and schema; evaluation only (nothing tuned on these).",
        "Gold by construction: no booking, no booking fields, no health items. Ids and counts",
        "only: no email text (the Enron sample is local only; its mirror,",
        "snoop2head/enron_aeslc_emails, shows no licence).",
        "",
        "| Set | Emails | Failed | False booking | With booking fields | Health items before"
        " filter (emails) | After filter (emails) | With tasks | With blockers |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, (s, _) in results.items():
        lines.append(
            f"| {name} | {s['emails']} | {s['failed']} | {s['false_booking']} "
            f"({_pct(s['false_booking_rate'])}) | {s['emails_with_booking_fields']} | "
            f"{s['health_items_before_filter']} ({s['emails_with_health_before_filter']}) | "
            f"{s['health_items_after_filter']} ({s['emails_with_health_after_filter']}) | "
            f"{s['emails_with_tasks']} | {s['emails_with_blockers']} |"
        )
    for name, (s, scores) in results.items():
        lines += ["", f"## {name}", ""]
        lines.append(f"- Categories: {s['categories']}")
        lines.append(f"- Booking fields set: {s['booking_field_counts']}")
        lines.append(f"- Failed (visible errors): {', '.join(s['failed_ids']) or 'none'}")
        for sc in scores:
            if sc.failed:
                lines.append(f"  - {sc.email_id}: {sc.error}")
        lines.append(f"- False booking: {', '.join(s['false_booking_ids']) or 'none'}")
        lines.append(
            f"- Health items after the filter: {', '.join(s['health_after_filter_ids']) or 'none'}"
        )
    lines.append("")
    return "\n".join(lines)


def scores_json(scores: Sequence[NegativeScore]) -> list[dict[str, Any]]:
    return [asdict(s) for s in scores]
