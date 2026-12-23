"""Sentence-level health cues for the R009 safety net (deterministic, no model).

R009 used to fire only when the email had health keywords and *no* health item was kept. An
email with one item extracted and a second need missed (or a need worded only with a food,
"niente noci") went through unflagged. This module finds every sentence that carries a health
cue, using the same enriched multilingual lexicon as the code enrichment (base synonyms plus
the reviewed Open Food Facts terms), so R009 can check that each one is covered by a kept item.

Two strengths of cue:
- **need**: a word that states a need (allergy, intolerance, coeliac, anaphylaxis, a diet,
  the generic health stems of :data:`~holidayops_core.extraction.lexicon.HEALTH_STEMS`);
- **food**: an allergen named with no need word in the sentence ("fish", "noci"). Weaker: many
  hotel emails mention food without any need ("seafood dinner").

Designed on the dev split only (validation log #59); offsets refer to the source text.
"""

import re
from dataclasses import dataclass

from holidayops_core.domain.allergens import (
    ALLERGENS,
    ALLERGY_WORDS,
    ANAPHYLAXIS_WORDS,
    DIETS,
    INTOLERANCE_WORDS,
    MEDICAL_WORDS,
)
from holidayops_core.extraction.enrichment import compile_terms, normalise_text
from holidayops_core.extraction.lexicon import health_mentions

_NEED_RE = compile_terms(
    (
        *ALLERGY_WORDS,
        *INTOLERANCE_WORDS,
        *MEDICAL_WORDS,
        *ANAPHYLAXIS_WORDS,
        *(s for d in DIETS for s in d.synonyms),
    )
)
_FOOD_RE = compile_terms(s for a in ALLERGENS for s in a.synonyms)
# A sentence ends at . ! ? or a line break; the end mark stays with its sentence.
_SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]*")


@dataclass(frozen=True)
class HealthCue:
    start: int
    end: int
    need: bool  # False: only an allergen name, no word stating a need


def sentences(text: str) -> list[tuple[int, int]]:
    """Sentence spans (start, end) of the text, surrounding blanks trimmed, empty ones skipped."""
    spans = []
    for m in _SENTENCE_RE.finditer(text):
        chunk = m.group(0)
        stripped = chunk.strip()
        if not stripped:
            continue
        start = m.start() + chunk.index(stripped)
        spans.append((start, start + len(stripped)))
    return spans


def health_cues(text: str) -> list[HealthCue]:
    """Every sentence of the text that names a health need or an allergen, in order."""
    cues = []
    for start, end in sentences(text):
        sentence = text[start:end]
        norm = normalise_text(sentence)
        need = bool(health_mentions(sentence)) or _NEED_RE.search(norm) is not None
        if need or _FOOD_RE.search(norm) is not None:
            cues.append(HealthCue(start, end, need))
    return cues


def uncovered(cues: list[HealthCue], covered: list[tuple[int, int]]) -> list[HealthCue]:
    """Cues no covered span (kept health items) overlaps."""
    return [c for c in cues if not any(s < c.end and c.start < e for s, e in covered)]
