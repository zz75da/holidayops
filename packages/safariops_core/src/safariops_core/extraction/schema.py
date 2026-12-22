"""Schemas of the email extraction.

Two layers:

- ``LLM*`` models are what the model must emit (flat, nullable, strings for dates: small
  models follow a simple schema more reliably; values are parsed and checked afterwards);
- ``FieldResult`` / ``HealthItemResult`` / ``ExtractionResult`` are what SafariOps stores:
  every value with its quote, code-point offsets, match kind and confidence.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from safariops_core.domain.enums import HealthKind, RequestCategory, Severity
from safariops_core.extraction.alignment import MatchKind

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


# Each field is EITHER absent ({"value": null}, no quote needed) OR given with a non-empty
# quote. The quote is required in the given branch: Ollama's schema-constrained decoding only
# forces required keys, and with an optional quote the model skipped grounding altogether
# (validation log #24). A value without a quote is therefore impossible, not just flagged.
class LLMAbsent(_Strict):
    value: None
    quote: None = None  # tolerated if the model writes it, never needed


class LLMText(_Strict):
    value: str
    quote: str = Field(min_length=1)


class LLMInt(_Strict):
    value: int = Field(ge=0, le=60)
    quote: str = Field(min_length=1)


class LLMCategory(_Strict):
    value: RequestCategory
    quote: str = Field(min_length=1)


TextField = LLMAbsent | LLMText
IntField = LLMAbsent | LLMInt
CategoryField = LLMAbsent | LLMCategory


class LLMHealthItem(_Strict):
    kind: HealthKind
    label: str = Field(min_length=1, max_length=120)
    severity: Severity
    traveller: str | None
    quote: str = Field(min_length=1)  # a health item without evidence is not accepted


class LLMExtraction(_Strict):
    # Every key required: the model always says something about every field.
    category: CategoryField
    client_name: TextField
    camp_code: TextField
    check_in: TextField
    check_out: TextField
    adults: IntField
    children: IntField
    dossier_reference: TextField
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
        """Payload for ``POST /requests``: health stays under its own key (split by the API)."""
        return {
            "fields": {k: v.model_dump(mode="json") for k, v in self.fields.items()},
            "health": [h.model_dump(mode="json") for h in self.health],
            # Health data too (same access rules); shown as "discarded by filter" in review.
            "discarded_health": [h.model_dump(mode="json") for h in self.discarded_health],
            "meta": {
                "ok": self.ok,
                "error": self.error,
                "attempts": self.attempts,
                "language": self.language,
            },
        }
