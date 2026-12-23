"""Schemas of the email extraction.

Two layers:

- ``LLM*`` models are what the model must emit (flat, nullable, strings for dates: small
  models follow a simple schema more reliably; values are parsed and checked afterwards);
- ``FieldResult`` / ``HealthItemResult`` / ``ExtractionResult`` are what HolidayOps stores:
  every value with its quote, code-point offsets, match kind and confidence.
"""

from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from holidayops_core.domain.enums import (
    DietCode,
    DietStrictness,
    HealthClass,
    HealthKind,
    RequestCategory,
    Severity,
)
from holidayops_core.extraction.alignment import MatchKind

FIELD_NAMES = (
    "category",
    "client_name",
    "camp_code",
    "check_in",
    "check_out",
    "adults",
    "children",
    "dossier_reference",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="ignore")


# Every key is *required* (nullable): Ollama's schema-constrained decoding only forces
# required keys, and an optional quote let the model skip grounding (validation log #24).
# There is no "absent" branch without a quote: offered one, the model declared every field
# absent (schema v4, log #31). "quote" comes before "value" so the evidence is generated
# before the value (ADR 008); a value without a quote is re-asked, then fails (R000).
class _Quoted(_Strict):
    @model_validator(mode="after")
    def _value_needs_quote(self) -> Self:
        value = getattr(self, "value", None)
        quote = getattr(self, "quote", None)
        if value is not None and not (quote and quote.strip()):
            raise ValueError("a value needs its exact quote from the email")
        return self


class LLMText(_Quoted):
    quote: str | None
    value: str | None


class LLMInt(_Quoted):
    quote: str | None
    value: int | None = Field(ge=0, le=60)


class LLMCategory(_Quoted):
    quote: str | None
    value: RequestCategory | None


class LLMHealthItem(_Strict):
    # Listed first for readers; Ollama's grammar still emits these keys alphabetically.
    quote: str = Field(min_length=1)  # a health item without evidence is not accepted
    kind: HealthKind
    label: str = Field(min_length=1, max_length=120)
    severity: Severity
    traveller: str | None


class LLMExtraction(_Strict):
    category: LLMCategory
    client_name: LLMText
    camp_code: LLMText
    check_in: LLMText
    check_out: LLMText
    adults: LLMInt
    children: LLMInt
    dossier_reference: LLMText
    health: list[LLMHealthItem] = Field(max_length=12)


class Grounding(BaseModel):
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    match: MatchKind = MatchKind.NONE
    score: float = 0.0
    confidence: float | None = None  # None when the field is absent from the email
    issues: list[str] = Field(default_factory=list)


class FieldResult(Grounding):
    value: Any = None  # JSON-serialisable: str, int or ISO date string

    @property
    def present(self) -> bool:
        return self.value is not None


class HealthItemResult(Grounding):
    kind: HealthKind
    label: str
    severity: Severity
    traveller: str | None = None
    # Set when the health filter changed the model's kind (e.g. a food filed as mobility).
    corrected_from: HealthKind | None = None
    # Derived by the deterministic enrichment (extraction/enrichment.py) from the verified
    # quote, never by the model (ADR 021). The guest's declaration (quote, kind, severity)
    # is kept as given: these fields may only add caution.
    normalized_class: HealthClass | None = None
    class_upgraded: bool = False  # normalized_class is stricter than the model's kind
    allergen_codes: list[str] = Field(default_factory=list)  # EU-n, US-..., CA-...
    cross_contamination: bool = False  # traces / cross-contamination mentioned
    anaphylaxis_risk: bool = False  # anaphylaxis, adrenaline pen or breathing difficulty
    diet_code: DietCode | None = None
    diet_strictness: DietStrictness | None = None
    clarify: list[str] = Field(default_factory=list)  # what to clarify with the guest


class DiscardedHealthItem(HealthItemResult):
    """A health item the filter set aside: kept with its reason, shown to the reviewer."""

    reason: str


class ExtractionResult(BaseModel):
    model: str
    latency_ms: int = 0
    attempts: int = 0
    ok: bool = True
    error: str | None = None
    language: str | None = None
    fields: dict[str, FieldResult] = Field(default_factory=dict)
    health: list[HealthItemResult] = Field(default_factory=list)
    discarded_health: list[DiscardedHealthItem] = Field(default_factory=list)
    # Fields where the model wrote the value before its quote (expected: quote first).
    key_order_issues: list[str] = Field(default_factory=list)
    # Source spans with instruction-like text aimed at an AI (rule R015); see injection.py.
    injection_spans: list[tuple[int, int]] = Field(default_factory=list)

    def field(self, name: str) -> FieldResult:
        return self.fields.get(name) or FieldResult()

    def value(self, name: str) -> Any:
        return self.field(name).value

    @property
    def min_confidence(self) -> float:
        """Lowest confidence over present fields and health items; 0 if nothing usable."""
        scores = [f.confidence for f in self.fields.values() if f.confidence is not None]
        scores += [h.confidence for h in self.health if h.confidence is not None]
        if not self.ok or not scores:
            return 0.0
        return min(scores)

    def to_payload(self) -> dict[str, Any]:
        """Payload for ``POST /v1/requests``: health stays under its own key (split by the API)."""
        return {
            "fields": {k: v.model_dump(mode="json") for k, v in self.fields.items()},
            "health": [h.model_dump(mode="json") for h in self.health],
            # Health data too (same access rules); shown as "discarded by filter" in review.
            "discarded_health": [h.model_dump(mode="json") for h in self.discarded_health],
            "meta": {
                "injection_spans": [list(span) for span in self.injection_spans],
                "ok": self.ok,
                "error": self.error,
                "attempts": self.attempts,
                "language": self.language,
            },
        }
