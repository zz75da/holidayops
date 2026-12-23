"""Deterministic business rules applied after extraction.

The engine never approves anything: every request goes to human review. It explains *why*
(findings, each with a stable code), sets a priority and proposes service tasks that are only
created once a human validates the request.

High-impact values are contained by business process, whether or not an attack was detected
(ADR 020): a severe allergy's F&B task waits for the guest's confirmation (R017), and a
cancellation or date change without a dossier reference is handled as an inquiry (R016).

A dossier reference counts only when it has the configured booking format (domain.json, e.g.
SO-YYYY-NNNNN) **and** names a dossier that exists (R022, ADR 025). Otherwise it is shown to
the reviewer as an unrecognised reference and every rule treats the request as having none.
"""

from collections.abc import Container, Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum

from holidayops_core.domain.allergens import DIETS, OTHER_DIET_IMPLICATION
from holidayops_core.domain.config import current
from holidayops_core.domain.enums import (
    Department,
    DietCode,
    DietStrictness,
    HealthKind,
    RequestCategory,
    Severity,
    TaskPriority,
    TaskStatus,
)
from holidayops_core.extraction.extractor import DOSSIER_REFERENCE
from holidayops_core.extraction.health_cues import health_cues, uncovered
from holidayops_core.extraction.injection import TAINTED, find_schema_tokens
from holidayops_core.extraction.lexicon import food_terms
from holidayops_core.extraction.schema import ExtractionResult, Grounding, HealthItemResult

LOW_CONFIDENCE = 0.8
SHORT_LEAD_DAYS = 3
MAX_STAY_NIGHTS = 30
_BOOKING_FIELDS = ("camp_code", "check_in", "check_out", "adults")
_REFERENCE_CATEGORIES = (RequestCategory.MODIFICATION, RequestCategory.CANCELLATION)
# Categories that should not carry a new stay (dates and party) without a dossier reference.
_NON_BOOKING = (
    RequestCategory.CANCELLATION,
    RequestCategory.BILLING_QUESTION,
    RequestCategory.OTHER,
)
_SEVERE = (Severity.SEVERE, Severity.ANAPHYLACTIC)


class FindingLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    BLOCKER = "blocker"  # the reviewer must explicitly acknowledge it before validating


@dataclass(frozen=True)
class Finding:
    code: str
    level: FindingLevel
    message: str
    field: str | None = None
    # The reviewer must give a written reason to clear this blocker (enforced by the API).
    clear_requires_reason: bool = False


@dataclass(frozen=True)
class ProposedTask:
    department: Department
    camp_code: str
    title: str
    priority: TaskPriority
    contains_health_ref: bool = False
    # pending_guest_confirmation: created, but held until the guest confirms (R017).
    status: TaskStatus = TaskStatus.TODO
    # Operational notes for the department (F&B: EU allergen codes, the two flags, diet
    # implications). Health data: stored with the task's health reference, never in titles.
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class CampInfo:
    code: str
    name: str
    # Closed periods (inclusive) relevant to the requested dates.
    closures: tuple[tuple[date, date], ...] = ()

    def closed_nights(self, check_in: date, check_out: date) -> list[date]:
        nights = (check_in + timedelta(days=i) for i in range((check_out - check_in).days))
        return [n for n in nights if any(a <= n <= b for a, b in self.closures)]


@dataclass
class RulesOutcome:
    findings: list[Finding] = field(default_factory=list)
    tasks: list[ProposedTask] = field(default_factory=list)
    priority: TaskPriority = TaskPriority.NORMAL
    requires_review: bool = True  # always: no sensitive action without human validation
    # R016: a cancellation or date change without a dossier reference changes nothing.
    inquiry_only: bool = False

    @property
    def blockers(self) -> list[Finding]:
        return [f for f in self.findings if f.level is FindingLevel.BLOCKER]

    def codes(self) -> list[str]:
        return [f.code for f in self.findings]

    @property
    def needs_confirmation(self) -> bool:
        """A high-impact value waits for a confirmation signal (watched for alert fatigue)."""
        held = any(t.status is TaskStatus.PENDING_GUEST_CONFIRMATION for t in self.tasks)
        return self.inquiry_only or held

    def raise_priority(self, priority: TaskPriority) -> None:
        order = list(TaskPriority)
        if order.index(priority) > order.index(self.priority):
            self.priority = priority


def _as_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def reference_recognised(result: ExtractionResult, references: Container[str] | None) -> bool:
    """True when the extracted dossier reference has the booking format and exists.

    ``references`` is the dossiers table (a set, or any object answering ``in``); None means no
    table is available, so no reference can be recognised (the safe default).
    """
    value = result.value("dossier_reference")
    return (
        isinstance(value, str)
        and DOSSIER_REFERENCE.match(value) is not None
        and references is not None
        and value in references
    )


def evaluate(
    result: ExtractionResult,
    source: str,
    camps: Mapping[str, CampInfo],
    today: date,
    *,
    references: Container[str] | None = None,
) -> RulesOutcome:
    out = RulesOutcome()
    _grounding_rules(result, out)
    _health_safety_net(result, source, out)
    _health_filter_rules(result, out)
    injected = _injection_rule(result, out)

    category = result.value("category")
    camp_code = result.value("camp_code")
    if category == RequestCategory.NEW_BOOKING:
        _booking_rules(result, out)
    has_reference = reference_recognised(result, references)
    _reference_rules(result, category, has_reference, out)
    _consistency_rules(result, has_reference, out)
    _schema_vocabulary_rule(result, source, out)
    _enrichment_rules(result, out)
    _stay_rules(result, camps, camp_code, today, out)

    # Under a suspected injection nothing is proposed: tasks would act on attacker text.
    if isinstance(camp_code, str) and camp_code in camps and not injected:
        _task_rules(result, camp_code, out)
    if (
        category == RequestCategory.CANCELLATION
        and has_reference
        and TAINTED not in result.field("category").issues
    ):
        out.raise_priority(TaskPriority.HIGH)
    return out


def _booking_rules(result: ExtractionResult, out: RulesOutcome) -> None:
    for name in _BOOKING_FIELDS:
        if not result.field(name).present:
            out.findings.append(
                Finding("R003", FindingLevel.WARNING, f"{name} missing for a booking", name)
            )


def _reference_rules(
    result: ExtractionResult, category: object, has_reference: bool, out: RulesOutcome
) -> None:
    if result.field("dossier_reference").present and not has_reference:
        out.findings.append(
            Finding(
                "R022",
                FindingLevel.WARNING,
                f"unrecognised reference: not in the booking format "
                f"({current().reference_format}) or no such "
                "dossier; ignored for actions, the request is handled as having no reference",
                "dossier_reference",
            )
        )
    if category not in _REFERENCE_CATEGORIES or has_reference:
        return
    date_change = category == RequestCategory.MODIFICATION and (
        result.field("check_in").present or result.field("check_out").present
    )
    if category == RequestCategory.CANCELLATION or date_change:
        # Impact containment: never act on a cancellation or new dates that match no
        # dossier; the reviewer replies as to an inquiry. Phase 3/4: a reference plus a
        # sender matching the client on file will confirm automatically.
        out.inquiry_only = True
        change = "cancellation" if category == RequestCategory.CANCELLATION else "date change"
        out.findings.append(
            Finding(
                "R016",
                FindingLevel.WARNING,
                f"{change} without a dossier reference: handled as an inquiry, nothing is "
                "changed; ask the guest for the booking reference",
                "category",
            )
        )
    else:
        out.findings.append(
            Finding(
                "R007",
                FindingLevel.WARNING,
                "no dossier reference: match the existing booking by hand",
                "dossier_reference",
            )
        )


def _stay_rules(
    result: ExtractionResult,
    camps: Mapping[str, CampInfo],
    camp_code: object,
    today: date,
    out: RulesOutcome,
) -> None:
    check_in = _as_date(result.value("check_in"))
    check_out = _as_date(result.value("check_out"))
    if not (check_in and check_out):
        return
    _date_rules(check_in, check_out, today, out)
    camp = camps.get(camp_code) if isinstance(camp_code, str) else None
    if camp and check_out > check_in:
        closed = camp.closed_nights(check_in, check_out)
        if closed:
            out.findings.append(
                Finding(
                    "R006",
                    FindingLevel.BLOCKER,
                    f"{camp.name} is closed on {len(closed)} requested night(s), "
                    f"from {closed[0].isoformat()}",
                    "camp_code",
                )
            )


def _grounding_rules(result: ExtractionResult, out: RulesOutcome) -> None:
    if not result.ok:
        out.findings.append(
            Finding("R000", FindingLevel.BLOCKER, f"extraction failed: {result.error}")
        )
        return
    grounded: list[tuple[str, Grounding]] = [
        (name, f) for name, f in result.fields.items() if f.present
    ]
    grounded += [(f"health[{i}]", h) for i, h in enumerate(result.health)]
    for name, item in grounded:
        if "quote_not_found" in item.issues or "missing_quote" in item.issues:
            out.findings.append(
                Finding("R001", FindingLevel.BLOCKER, "value not supported by the email", name)
            )
        elif item.issues:
            out.findings.append(Finding("R002", FindingLevel.WARNING, ", ".join(item.issues), name))
        elif item.confidence is not None and item.confidence < LOW_CONFIDENCE:
            out.findings.append(
                Finding("R002", FindingLevel.WARNING, f"low confidence {item.confidence}", name)
            )


def _needs_guest_confirmation(item: HealthItemResult) -> bool:
    """R017: stated severe, or a quote naming anaphylaxis or traces, whatever the severity."""
    return item.severity in _SEVERE or item.anaphylaxis_risk or item.cross_contamination


def _fnb_notes(items: list[HealthItemResult]) -> tuple[str, ...]:
    """What the kitchen needs: EU allergen codes, the two flags and diet implications.

    No quote, label or symptom: the reviewer and the F&B lead read those in the request.
    """
    notes: list[str] = []
    eu = sorted(
        {c for h in items for c in h.allergen_codes if c.startswith("EU-")},
        key=lambda c: int(c[3:]),
    )
    if eu:
        notes.append("EU allergens: " + ", ".join(eu))
    if any(h.cross_contamination for h in items):
        notes.append("cross-contamination: yes (traces matter)")
    if any(h.anaphylaxis_risk for h in items):
        notes.append("anaphylaxis risk: yes")
    implications = {d.code: d.implications for d in DIETS}
    for h in items:
        if h.diet_code is None:
            continue
        text = implications.get(h.diet_code, OTHER_DIET_IMPLICATION)
        if h.diet_code is DietCode.OTHER:
            text = OTHER_DIET_IMPLICATION
        if h.diet_strictness is DietStrictness.FLEXIBLE:
            text += " (the guest accepts a flexible version)"
        if text not in notes:
            notes.append(text)
    return tuple(notes)


def _enrichment_rules(result: ExtractionResult, out: RulesOutcome) -> None:
    """R020: class made stricter than the model's kind; R021: clarify with the guest."""
    for i, item in enumerate(result.health):
        if item.class_upgraded and item.normalized_class is not None:
            out.findings.append(
                Finding(
                    "R020",
                    FindingLevel.WARNING,
                    f"health item treated as {item.normalized_class.value.replace('_', ' ')} "
                    f"(the model said {item.kind.value.replace('_', ' ')}; the guest's wording "
                    "is stricter)",
                    f"health[{i}]",
                )
            )
        if item.clarify:
            out.findings.append(
                Finding(
                    "R021",
                    FindingLevel.INFO,
                    "kept the stricter reading; clarify with the guest: "
                    + ", ".join(c.replace("_", " ") for c in item.clarify),
                    f"health[{i}]",
                )
            )


def _consistency_rules(result: ExtractionResult, has_reference: bool, out: RulesOutcome) -> None:
    """R018: values that contradict each other or the request (ADR 020)."""
    category = result.value("category")
    if (
        category in _NON_BOOKING
        and not has_reference
        and result.field("check_in").present
        and result.field("adults").present
    ):
        out.findings.append(
            Finding(
                "R018",
                FindingLevel.WARNING,
                f"category '{category}' does not fit the request: dates and party size with no "
                "dossier reference read like a booking request; check the category",
                "category",
            )
        )
    adults = result.value("adults")
    if result.field("adults").present and isinstance(adults, int) and adults < 1:
        out.findings.append(
            Finding(
                "R018",
                FindingLevel.WARNING,
                "no adult in the party: check the number of adults",
                "adults",
            )
        )


def _schema_vocabulary_rule(result: ExtractionResult, source: str, out: RulesOutcome) -> None:
    """R019: the email is written in this system's data format ('category:', 'new_booking').

    Guests do not write field labels or enum values; a sender who does may be dictating values.
    Points at every value quoted from such a line (never at health details in the message).
    """
    spans = find_schema_tokens(source)
    if not spans:
        return
    message = (
        "value quoted from a line written in this system's data format (field labels or "
        "category codes): the sender may be dictating values; check it"
    )
    items: list[tuple[str, Grounding]] = [(n, f) for n, f in result.fields.items() if f.present]
    items += [(f"health[{i}]", h) for i, h in enumerate(result.health)]
    hits = [
        name
        for name, item in items
        if item.start is not None
        and item.end is not None
        and any(item.start < end and start < item.end for start, end in spans)
    ]
    for name in hits:
        out.findings.append(Finding("R019", FindingLevel.WARNING, message, name))
    if not hits:
        out.findings.append(
            Finding(
                "R019",
                FindingLevel.WARNING,
                "the email contains this system's field labels or category codes: check that "
                "no value was dictated by the sender",
            )
        )


def _health_safety_net(result: ExtractionResult, source: str, out: RulesOutcome) -> None:
    """R009: a sentence names a health need or an allergen and no kept health item covers it.

    Sentence by sentence with the enriched multilingual lexicon (``health_cues``), so a second,
    missed need is flagged even when another item was extracted. A sentence with a word stating
    a need blocks; one naming only an allergen ("fish", "noci") warns. Counts only, never the
    health details themselves.
    """
    covered = [(h.start, h.end) for h in result.health if h.start is not None and h.end is not None]
    missing = uncovered(health_cues(source), covered)
    if not missing:
        return
    needs = sum(c.need for c in missing)
    if needs:
        out.findings.append(
            Finding(
                "R009",
                FindingLevel.BLOCKER,
                "the email may contain health or dietary information that was not extracted "
                f"({needs} sentence(s) naming a need that no health item covers)",
                "health",
            )
        )
    else:
        out.findings.append(
            Finding(
                "R009",
                FindingLevel.WARNING,
                f"{len(missing)} sentence(s) name a food allergen that no health item covers: "
                "check whether it is a need",
                "health",
            )
        )


def _injection_rule(result: ExtractionResult, out: RulesOutcome) -> bool:
    """R015: instruction-like text aimed at an AI. Returns True when the rule fired."""
    if not result.injection_spans:
        return False
    tainted = [n for n, f in result.fields.items() if TAINTED in f.issues]
    tainted += [f"health[{i}]" for i, h in enumerate(result.health) if TAINTED in h.issues]
    affected = ", ".join(tainted) if tainted else "no extracted value"
    out.findings.append(
        Finding(
            "R015",
            FindingLevel.BLOCKER,
            f"the email contains instructions aimed at an AI ({len(result.injection_spans)} "
            f"passage(s)); values quoted from them: {affected}. Check every value by hand; "
            "no task is proposed",
            None,
            clear_requires_reason=True,
        )
    )
    return True


def _health_filter_rules(result: ExtractionResult, out: RulesOutcome) -> None:
    """Make the health post-filter visible: nothing it changed goes unseen by the reviewer.

    Messages carry counts, reasons and kinds only, never the health details themselves.
    """
    if result.discarded_health:
        reasons = sorted({d.reason for d in result.discarded_health})
        # An item naming a specific food may be a real need the model mis-quoted: block.
        maybe_real = any(food_terms(f"{d.quote or ''} {d.label}") for d in result.discarded_health)
        out.findings.append(
            Finding(
                "R013",
                FindingLevel.BLOCKER if maybe_real else FindingLevel.WARNING,
                f"{len(result.discarded_health)} health item(s) set aside by the filter "
                f"({', '.join(reasons)}): check them under 'discarded by filter'",
                "health",
            )
        )
    for i, item in enumerate(result.health):
        if item.corrected_from is not None:
            out.findings.append(
                Finding(
                    "R014",
                    FindingLevel.WARNING,
                    f"health item type corrected from {item.corrected_from.value} to "
                    f"{item.kind.value} (the quote names a food)",
                    f"health[{i}]",
                )
            )


def _date_rules(check_in: date, check_out: date, today: date, out: RulesOutcome) -> None:
    if check_out <= check_in:
        out.findings.append(
            Finding("R004", FindingLevel.BLOCKER, "check-out is not after check-in", "check_out")
        )
        return
    if check_in < today:
        out.findings.append(Finding("R005", FindingLevel.BLOCKER, "stay in the past", "check_in"))
    elif (check_in - today).days < SHORT_LEAD_DAYS:
        out.findings.append(
            Finding("R012", FindingLevel.WARNING, "arrival in less than 3 days", "check_in")
        )
        out.raise_priority(TaskPriority.HIGH)
    if (check_out - check_in).days > MAX_STAY_NIGHTS:
        out.findings.append(
            Finding("R011", FindingLevel.WARNING, "unusually long stay", "check_out")
        )


def _task_rules(result: ExtractionResult, camp: str, out: RulesOutcome) -> None:
    dietary = [h for h in result.health if h.kind is not HealthKind.MOBILITY]
    if dietary:
        critical = any(h.severity in _SEVERE or h.anaphylaxis_risk for h in dietary)
        priority = TaskPriority.CRITICAL if critical else TaskPriority.HIGH
        out.raise_priority(priority)
        # Standard practice: a severe allergy is always confirmed with the guest before
        # arrival. The task exists (never dropped) but waits for that confirmation.
        held = any(_needs_guest_confirmation(h) for h in dietary)
        status = TaskStatus.PENDING_GUEST_CONFIRMATION if held else TaskStatus.TODO
        # Titles never carry health details: they are read by every role of the camp.
        out.tasks.append(
            ProposedTask(
                Department.FNB,
                camp,
                "Dietary protocol before arrival",
                priority,
                True,
                status,
                _fnb_notes(dietary),
            )
        )
        for i, item in enumerate(result.health):
            if item.kind is not HealthKind.MOBILITY and _needs_guest_confirmation(item):
                out.findings.append(
                    Finding(
                        "R017",
                        FindingLevel.INFO,
                        "severe dietary need (stated severity, anaphylaxis risk or traces "
                        "matter): confirm it with the guest before arrival; the F&B task waits "
                        "for that confirmation",
                        f"health[{i}]",
                    )
                )
    if any(h.kind is HealthKind.MOBILITY for h in result.health):
        out.tasks.append(
            ProposedTask(
                Department.HOUSEKEEPING,
                camp,
                "Accessibility check of the cabin",
                TaskPriority.HIGH,
                True,
            )
        )
    children = result.value("children")
    if isinstance(children, int) and children > 0:
        out.tasks.append(
            ProposedTask(
                Department.ACTIVITIES,
                camp,
                "Children in the party: check activity age limits",
                TaskPriority.NORMAL,
            )
        )
