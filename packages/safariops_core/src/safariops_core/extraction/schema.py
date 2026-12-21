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


class LLMText(_Strict):
    value: str | None = None
    quote: str | None = None


class LLMInt(_Strict):
    value: int | None = Field(default=None, ge=0, le=60)
    quote: str | None = None


class LLMCategory(_Strict):
    value: RequestCategory | None = None
    quote: str | None = None


class LLMHealthItem(_Strict):
    kind: HealthKind
    label: str = Field(min_length=1, max_length=120)
    severity: Severity = Severity.UNKNOWN
    traveller: str | None = None
    quote: str | None = None


class LLMExtraction(_Strict):
    category: LLMCategory = Field(default_factory=LLMCategory)
    client_name: LLMText = Field(default_factory=LLMText)
    camp_code: LLMText = Field(default_factory=LLMText)
    check_in: LLMText = Field(default_factory=LLMText)
    check_out: LLMText = Field(default_factory=LLMText)
    adults: LLMInt = Field(default_factory=LLMInt)
    children: LLMInt = Field(default_factory=LLMInt)
    dossier_reference: LLMText = Field(default_factory=LLMText)
    health: list[LLMHealthItem] = Field(default_factory=list)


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


class ExtractionResult(BaseModel):
    model: str
    latency_ms: int = 0
    attempts: int = 0
    ok: bool = True
    error: str | None = None
    language: str | None = None
    fields: dict[str, FieldResult] = Field(default_factory=dict)
    health: list[HealthItemResult] = Field(default_factory=list)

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
            "meta": {
                "ok": self.ok,
                "error": self.error,
                "attempts": self.attempts,
                "language": self.language,
            },
        }
