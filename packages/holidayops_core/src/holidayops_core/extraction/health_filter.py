"""Deterministic post-filter for the health items a model returns.

Small models fill the health list when an email has none: placeholders ("unknown", "no data")
and statements of absence ("no allergies or special diets"). The filter sets those items aside
without deleting them: each one keeps its data and a reason, and the review screen shows it as
"discarded by filter", so a human can restore it.

Recall comes first for health data, so the filter is conservative:

- it only sets aside a quote that is not in the email, a bare placeholder, or a sentence that
  says there is **no** health need at all ("no allergies", "aucune allergie", "keine
  Allergien", "nessuna allergia");
- a quote naming a specific food or diet is always kept: "no nuts please", "sans gluten",
  "keine Nüsse", "senza lattosio" are requirements, and "no allergies, but Tom is vegetarian"
  still carries a need.

It also corrects one kind error: an item filed as ``mobility`` whose quote names a food is an
allergy or an intolerance (the original kind is kept in ``corrected_from`` for the reviewer).
"""

import re
from collections.abc import Sequence
from enum import StrEnum

from holidayops_core.domain.enums import HealthKind
from holidayops_core.extraction.alignment import MatchKind
from holidayops_core.extraction.lexicon import fold, food_terms, strip_accents
from holidayops_core.extraction.schema import DiscardedHealthItem, HealthItemResult


class DiscardReason(StrEnum):
    QUOTE_NOT_FOUND = "quote_not_found"
    PLACEHOLDER = "placeholder"
    STATES_ABSENCE = "states_absence"


# A quote made only of one of these says nothing about the traveller.
_PLACEHOLDERS = frozenset(
    {
        "none", "n/a", "na", "nil", "null", "unknown", "not known", "no data", "no info",
        "not mentioned", "none mentioned", "not specified", "not stated", "not provided",
        "nothing", "-", "aucun", "aucune", "rien", "keine", "nichts", "nessuno", "nessuna",
        "niente",
    }
)  # fmt: skip

# Negation, then up to three filler words (determiners, qualifiers, "have"), then a GENERIC
# health word. A specific food after the negation never matches: "no nuts" is a requirement.
_NEGATION = (
    r"no|not|none|without|zero|don'?t(?: have)?|do not(?: have)?|doesn'?t(?: have)?"
    r"|does not(?: have)?|haven'?t(?: got)?|aucune?|pas d['e ]?|sans|nul(?:le)?|ni"
    r"|kein(?:e|en|er|es)?|ohne|nicht|nessun[oa]?|niente|senza|non(?: \w+)?|ne"
)
_FILLER = (
    r"any|known|special|specific|particular|other|real|food|dietary|medical|health|kind of"
    r"|sort of|significant|particulier\w*|speciaux|speciale?s?|alimentaire\w*|connue?s?|autres?"
    r"|de|d'|besonder\w*|bekannt\w*|sonstig\w*|weiter\w*|speziell\w*|particolar\w*|alimentar\w*"
    r"|not[aei]|altr[aei]|speciali|alcun[ao]?|irgendwelche"
)
_GENERIC = (
    r"allerg\w*|intoleran\w*|intolleranz\w*|unvertraglichkeit\w*|diet\w*|diat\w*|regime\w*"
    r"|ernahrung\w*|requirement\w*|restriction\w*|restrizion\w*|einschrankung\w*|need\w*"
    r"|besoin\w*|esigenz\w*|condition\w*|issue\w*|concern\w*|contrainte\w*"
)
_ABSENCE = re.compile(
    rf"\b(?:{_NEGATION})(?:\s+|(?<='))(?:(?:{_FILLER})(?:\s+|(?<='))){{0,3}}(?:{_GENERIC})\b"
    r"|\bnot allergic\b|\ballergic to nothing\b|\bnothing to (?:declare|report)\b",
    re.UNICODE,
)


def _normalised(text: str) -> str:
    text = strip_accents(fold(text)).replace("\u2019", "'")
    return re.sub(r"\s+", " ", text).strip()


def is_placeholder(quote: str) -> bool:
    return _normalised(quote).strip(" .!,;:()[]\"'") in _PLACEHOLDERS


def states_absence(quote: str) -> bool:
    """True when the quote says there is no health need, and names no specific food or diet."""
    return bool(_ABSENCE.search(_normalised(quote))) and not food_terms(quote)


def _discard(item: HealthItemResult, reason: DiscardReason) -> DiscardedHealthItem:
    return DiscardedHealthItem(**item.model_dump(), reason=reason.value)


def _food_kind(item: HealthItemResult) -> HealthKind | None:
    """The kind a `mobility` item should have when its quote names a food, else None."""
    if item.kind is not HealthKind.MOBILITY:
        return None
    text = f"{item.quote or ''} {item.label}"
    if not food_terms(text):
        return None
    allergic = re.search(r"allerg|anaphyla|epipen", _normalised(text))
    return HealthKind.ALLERGY if allergic else HealthKind.INTOLERANCE


def filter_health(
    items: Sequence[HealthItemResult],
) -> tuple[list[HealthItemResult], list[DiscardedHealthItem]]:
    """Split grounded items into (kept, set aside). Kept items may have a corrected kind."""
    kept: list[HealthItemResult] = []
    discarded: list[DiscardedHealthItem] = []
    for item in items:
        quote = item.quote or ""
        if item.match is MatchKind.NONE:
            discarded.append(_discard(item, DiscardReason.QUOTE_NOT_FOUND))
        elif is_placeholder(quote):
            discarded.append(_discard(item, DiscardReason.PLACEHOLDER))
        elif states_absence(quote):
            discarded.append(_discard(item, DiscardReason.STATES_ABSENCE))
        else:
            kind = _food_kind(item)
            if kind is None:
                kept.append(item)
            else:
                kept.append(item.model_copy(update={"kind": kind, "corrected_from": item.kind}))
    return kept, discarded
