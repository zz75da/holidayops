"""Deterministic enrichment of health items after extraction (ADR 021).

The LLM schema and prompt are frozen; this adds, from the *verified quote* only:

- ``normalized_class`` (food allergy, intolerance, medical condition, dietary preference,
  other health) and ``allergen_codes`` (EU Annex II, US FDA, Health Canada);
- ``cross_contamination`` and ``anaphylaxis_risk`` flags;
- ``diet_code`` and ``diet_strictness`` for dietary regimes;
- ``clarify``: what to confirm with the guest when the reading is ambiguous.

Asymmetric safety principle: the guest's declaration (quote, kind, severity) is never
changed and never downgraded ("allergic to milk" never becomes an intolerance). The class may
only become stricter (flagged, rule R020); when two readings are possible, the stricter one is
kept and a clarification is proposed (rule R021). Matching is on accent-free, lower-cased text.
"""

import re
from collections.abc import Iterable, Sequence

from holidayops_core.domain.allergens import (
    ALLERGENS,
    ALLERGY_WORDS,
    ANAPHYLAXIS_WORDS,
    CROSS_CONTAMINATION_WORDS,
    DIETS,
    FLEXIBLE_WORDS,
    INTOLERANCE_WORDS,
    MEDICAL_WORDS,
    STRICT_WORDS,
)
from holidayops_core.domain.enums import (
    DietCode,
    DietStrictness,
    HealthClass,
    HealthKind,
    Severity,
)
from holidayops_core.extraction.lexicon import fold, strip_accents
from holidayops_core.extraction.schema import HealthItemResult

CLARIFY_CLASS = "class"  # the model's kind and the quote disagree
CLARIFY_SEVERITY = "severity"  # an allergy or condition without a stated severity
CLARIFY_ALLERGEN_GROUP = "allergen_group"  # "nuts", "shellfish", "seafood"
CLARIFY_DIET_STRICTNESS = "diet_strictness"  # certified diet, strictness unclear

_RANK = {
    HealthClass.OTHER_HEALTH: 0,
    HealthClass.DIETARY_PREFERENCE: 1,
    HealthClass.FOOD_INTOLERANCE: 2,
    HealthClass.FOOD_ALLERGY: 3,
    HealthClass.MEDICAL_CONDITION: 3,
}
_FROM_KIND = {
    HealthKind.ALLERGY: HealthClass.FOOD_ALLERGY,
    HealthKind.INTOLERANCE: HealthClass.FOOD_INTOLERANCE,
    HealthKind.DIETARY_PREFERENCE: HealthClass.DIETARY_PREFERENCE,
    HealthKind.MOBILITY: HealthClass.OTHER_HEALTH,
}


def _term(term: str) -> str:
    bare = re.escape(normalise_text(term.rstrip("*!")))
    bare = bare.replace(r"\ ", r"[\s-]+")  # "tree nut" also matches "tree-nut"
    if term.endswith("*"):
        return bare
    if term.endswith("!"):
        return bare + r"(?!\w)"
    return bare + r"(?:s|es|e|en|i|a)?(?!\w)"


def compile_terms(terms: Iterable[str]) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(_term(t) for t in terms) + ")")


def normalise_text(text: str) -> str:
    # Ligatures are not accents: "cœliaque" -> "coeliaque", "œuf" -> "oeuf".
    folded = strip_accents(fold(text)).replace("\u2019", "'")
    return folded.replace("œ", "oe").replace("æ", "ae")


_ALLERGEN_RE = [(a, compile_terms(a.synonyms)) for a in ALLERGENS]
_ALLERGY_RE = compile_terms(ALLERGY_WORDS)
_INTOLERANCE_RE = compile_terms(INTOLERANCE_WORDS)
_MEDICAL_RE = compile_terms(MEDICAL_WORDS)
_ANAPHYLAXIS_RE = compile_terms(ANAPHYLAXIS_WORDS)
_CROSS_RE = compile_terms(CROSS_CONTAMINATION_WORDS)
_DIET_RE = [(d, compile_terms(d.synonyms)) for d in DIETS]
_FLEXIBLE_RE = compile_terms(FLEXIBLE_WORDS)
_STRICT_RE = compile_terms(STRICT_WORDS)


def allergen_codes(text: str) -> tuple[list[str], bool]:
    """Codes named in the text (sorted, EU first) and whether a group word was ambiguous."""
    rest = normalise_text(text)
    codes: set[str] = set()
    ambiguous = False
    for allergen, pattern in sorted(_ALLERGEN_RE, key=lambda p: p[0].ambiguous):
        if pattern.search(rest):
            codes.update(allergen.codes)
            ambiguous = ambiguous or allergen.ambiguous
            if not allergen.ambiguous:  # group words are read on what is left
                rest = pattern.sub(" ", rest)
    return sorted(codes, key=_code_order), ambiguous


def _code_order(code: str) -> tuple[int, int, str]:
    region, _, rest = code.partition("-")
    order = {"EU": 0, "US": 1, "CA": 2}.get(region, 3)
    return (order, int(rest) if rest.isdigit() else 0, rest)


def diet_of(text: str) -> DietCode | None:
    norm = normalise_text(text)
    return next((d.code for d, pattern in _DIET_RE if pattern.search(norm)), None)


def strictness_of(text: str) -> tuple[DietStrictness, bool]:
    """Strictness read from the text, and whether it is unclear (both kinds of cue)."""
    norm = normalise_text(text)
    flexible = bool(_FLEXIBLE_RE.search(norm))
    strict = bool(_STRICT_RE.search(_FLEXIBLE_RE.sub(" ", norm)))
    if strict and flexible:
        return DietStrictness.STRICT, True  # never downgrade: keep strict, clarify
    if strict:
        return DietStrictness.STRICT, False
    if flexible:
        return DietStrictness.FLEXIBLE, False
    return DietStrictness.UNKNOWN, False


def _quoted_class(norm: str) -> HealthClass | None:
    if _MEDICAL_RE.search(norm):
        return HealthClass.MEDICAL_CONDITION
    if _ALLERGY_RE.search(norm):
        return HealthClass.FOOD_ALLERGY
    if _INTOLERANCE_RE.search(norm):
        return HealthClass.FOOD_INTOLERANCE
    return None


def _normalized_class(base: HealthClass, norm: str, clarify: list[str]) -> HealthClass:
    """The class the quote supports, given the model's kind; asks when they disagree."""
    quoted = _quoted_class(norm)
    cls = base
    if quoted is not None and _RANK[quoted] >= _RANK[base] and base is not HealthClass.OTHER_HEALTH:
        cls = quoted  # equal rank: a named condition (coeliac) is more precise than "allergy"
    elif quoted is not None and base is HealthClass.OTHER_HEALTH and _RANK[quoted] >= 2:
        cls = quoted  # a mobility item quoting an allergy (the filter catches most of these)
    elif quoted is not None and _RANK[quoted] < _RANK[base]:
        clarify.append(CLARIFY_CLASS)  # the model read more than the quote says: keep, ask
    if _ALLERGY_RE.search(norm) and _INTOLERANCE_RE.search(norm):
        clarify.append(CLARIFY_CLASS)
    return cls


def _diet(
    text: str, cls: HealthClass, clarify: list[str]
) -> tuple[DietCode | None, DietStrictness | None]:
    diet = diet_of(text)
    if diet is None and cls is HealthClass.DIETARY_PREFERENCE:
        diet = DietCode.OTHER
    if diet is None:
        return None, None
    strictness, unclear = strictness_of(text)
    certified = diet in (DietCode.HALAL, DietCode.KOSHER)
    if unclear or (certified and strictness is DietStrictness.UNKNOWN):
        clarify.append(CLARIFY_DIET_STRICTNESS)
    return diet, strictness


def enrich_item(item: HealthItemResult) -> HealthItemResult:
    """A copy of the item with the derived fields set; the declaration itself is unchanged."""
    text = item.quote or ""
    norm = normalise_text(text)
    clarify: list[str] = []
    base = _FROM_KIND[item.kind]
    cls = _normalized_class(base, norm, clarify)
    codes, ambiguous = allergen_codes(text)
    if ambiguous:
        clarify.append(CLARIFY_ALLERGEN_GROUP)
    anaphylaxis = bool(_ANAPHYLAXIS_RE.search(norm))
    if (
        cls in (HealthClass.FOOD_ALLERGY, HealthClass.MEDICAL_CONDITION)
        and item.severity is Severity.UNKNOWN
        and not anaphylaxis
    ):
        clarify.append(CLARIFY_SEVERITY)
    diet, strictness = _diet(text, cls, clarify)
    return item.model_copy(
        update={
            "normalized_class": cls,
            "class_upgraded": _RANK[cls] > _RANK[base],
            "allergen_codes": codes,
            "cross_contamination": bool(_CROSS_RE.search(norm)),
            "anaphylaxis_risk": anaphylaxis,
            "diet_code": diet,
            "diet_strictness": strictness,
            "clarify": sorted(set(clarify)),
        }
    )


def enrich_health(items: Sequence[HealthItemResult]) -> list[HealthItemResult]:
    return [enrich_item(i) for i in items]
