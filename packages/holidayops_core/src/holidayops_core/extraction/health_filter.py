"""Deterministic post-filter for the health items a model returns.

Small models fill the health list when an email has none: placeholders ("unknown", "no data")
and statements of absence ("no allergies or special diets"). The filter sets those items aside
without deleting them: each one keeps its data and a reason, and the review screen shows it as
"discarded by filter", so a human can restore it.

Recall comes first for health data, so the filter is conservative:

- it only sets aside a quote that is not in the email, a bare placeholder, a sentence that
  says there is **no** health need at all ("no allergies", "aucune allergie", "keine
  Allergien", "nessuna allergia"), or a quote with no health or diet term (below);
- a quote naming a specific food or diet is always kept: "no nuts please", "sans gluten",
  "keine Nüsse", "senza lattosio" are requirements, and "no allergies, but Tom is vegetarian"
  still carries a need.

It also corrects one kind error: an item filed as ``mobility`` whose quote names a food is an
allergy or an intolerance (the original kind is kept in ``corrected_from`` for the reviewer).

Last check (log #52): a quote that contains no health or diet term at all is set aside
(``no_health_term``). Real emails showed the model filing room complaints as health items
("bathroom floor wet near shower" as an allergy), quoted exactly, so the quote check keeps
them. The lexicon is broad on purpose: foods and allergens (the enrichment lexicon), diets,
medical conditions, symptoms and mobility aids in 4 languages, so a need named without the
word "allergy" ("sesame", "Atemnot", "hives", "gonfiore") is kept.
"""

import re
from collections.abc import Sequence
from enum import StrEnum

from holidayops_core.domain.allergens import (
    ALLERGENS,
    ALLERGY_WORDS,
    ANAPHYLAXIS_WORDS,
    CROSS_CONTAMINATION_WORDS,
    DIETS,
    INTOLERANCE_WORDS,
    MEDICAL_WORDS,
)
from holidayops_core.domain.enums import HealthKind
from holidayops_core.extraction.alignment import MatchKind
from holidayops_core.extraction.enrichment import compile_terms, normalise_text
from holidayops_core.extraction.lexicon import FOOD_TERMS, fold, food_terms, strip_accents
from holidayops_core.extraction.schema import DiscardedHealthItem, HealthItemResult


class DiscardReason(StrEnum):
    QUOTE_NOT_FOUND = "quote_not_found"
    PLACEHOLDER = "placeholder"
    STATES_ABSENCE = "states_absence"
    NO_HEALTH_TERM = "no_health_term"


# Terms of the health lexicon (accent-free, lower case; "*" = stem, "!" = exact word, otherwise
# an optional plural ending). Words that also describe rooms are left out or narrowed:
# "pressione" (water pressure), "faint" (a faint smell), "herz" (herzlich), "lift", "stairs",
# "air conditioning", "paint", "breathtaking", "cramped", a window "blind", "gonflable" and
# "gonfiabile" (inflatable), "marcher"/"gehen" (to work / to go), "cane" (Italian: dog), "food".
_DIET_WORDS = (
    "diet*", "dietary", "regime alimentaire", "regime!", "diat*", "ernahrung*", "dieta",
    "dietetic*", "food allerg*", "food intoleran*", "food poisoning",
    "can't eat", "cannot eat", "can not eat", "doesn't eat", "does not eat", "don't eat",
    "do not eat", "ne mange", "ne peut pas manger", "isst kein*", "darf kein*", "non mangia",
    "non puo mangiare", "sugar free", "sugar-free", "sans sucre", "zuckerfrei", "senza zucchero",
)  # fmt: skip
_CONDITION_WORDS = (
    # en
    "asthma*", "epilep*", "seizure*", "heart condition", "heart problem*", "cardiac",
    "pacemaker", "pregnan*", "insulin", "blood pressure", "hypertension", "migraine*",
    "medical", "medication*", "medicine*", "inhaler", "oxygen", "dialysis", "disabilit*",
    "disabled", "deaf*", "visually impaired", "hearing aid", "autis*", "dementia", "alzheimer*",
    "arthritis", "injur*", "injured", "surgery", "physician", "doctor", "hospital*", "ill!",
    "illness*", "sick*", "health*", "condition!", "conditions!", "chronic", "pain!", "pains!",
    "painful",
    # fr
    "asthme", "epilepsi*", "cardiaque", "enceinte", "grossesse", "insuline",
    "tension arterielle", "medicament*", "medical*", "handicap*", "sourd*", "aveugle", "malad*",
    "medecin*", "hopital", "blessure*", "blesse*", "sante", "douleur*", "malvoyant*",
    # de
    "asthma", "epilepsi*", "herzkrank*", "herzerkrank*", "herzschrittmacher", "schwanger*",
    "blutdruck", "migrane", "medikament*", "medizin*", "behinder*", "gehorlos*", "krank*",
    "arzt", "arztin", "verletz*", "gesundheit*", "schmerz*", "chronisch*",
    # it
    "asma", "epiless*", "cardiopat*", "incinta", "gravidanza", "insulina", "emicrania",
    "farmac*", "medicin*", "medic*", "disabil*", "sordo", "sorda", "cieco", "cieca", "malat*",
    "ospedal*", "ferit*", "salute", "dolor*", "cronic*", "ipovedent*",
)  # fmt: skip
_SYMPTOM_WORDS = (
    # en
    "breath!", "breathe*", "breathing", "breathless*", "wheez*", "hives", "rash*", "itch*",
    "swell*", "swollen", "vomit*", "nause*",
    "diarrh*", "dizz*", "fainted", "fainting", "headache*", "stomach ache", "stomach pain",
    "cramp!", "cramps!", "fever*", "bleed*", "unconscious", "reaction*", "throat",
    # fr
    "respir*", "essouffl*", "urticaire", "eruption*", "demangeaison*", "gonfle!", "gonflee*",
    "gonflement*",
    "oedeme", "vomi*", "nausee*", "diarrhee*", "vertige*", "evanoui*", "mal de tete",
    "maux de tete", "mal au ventre", "fievre", "saign*", "reaction*", "mal de gorge",
    "mal a la gorge",
    # de
    "atem*", "kurzatmig*", "nesselsucht", "quaddel*", "ausschlag", "juck*", "schwellung*",
    "geschwollen", "anschwell*", "erbrech*", "ubelkeit", "durchfall", "schwindel*",
    "ohnmacht*", "kopfschmerz*", "bauchschmerz*", "fieber", "blut*", "reaktion*", "hals",
    # it
    "respir*", "fiato", "orticaria", "eruzion*", "prurit*", "gonfior*", "gonfio!", "gonfia!",
    "gonfie!", "gonfiat*", "vomit*",
    "nausea", "diarrea", "vertigin*", "svenim*", "mal di testa", "mal di pancia", "febbre",
    "sangu*", "reazion*", "gola",
)  # fmt: skip
_MOBILITY_WORDS = (
    # en
    "wheelchair*", "mobility", "walker", "walking frame", "walking stick", "crutch*",
    "rollator", "step-free", "step free", "accessible", "accessibility", "ramp", "can't walk",
    "cannot walk", "difficulty walking", "limp*", "knee*", "hip!", "hips", "leg!", "legs",
    "ankle*", "back problem*", "frail", "elderly",
    # fr
    "fauteuil roulant", "mobilite", "pmr", "deambulateur", "canne", "bequille*",
    "plain-pied", "plain pied", "sans marche*", "genou*", "hanche*", "cheville*",
    "mal a marcher", "difficulte a marcher", "difficultes a marcher",
    # de
    "rollstuhl*", "gehbehinder*", "gehhilfe", "krucke*", "gehstock", "barrierefrei*",
    "stufenlos*", "knie", "hufte*", "knochel*", "schlecht gehen", "nicht gut gehen",
    # it
    "sedia a rotelle", "carrozzina", "mobilita", "deambulatore", "stampell*", "bastone",
    "senza barriere", "accessibil*", "ginocchi*", "anca", "caviglia", "camminare",
)  # fmt: skip

_HEALTH_TERMS_RE = compile_terms(
    (
        *ALLERGY_WORDS,
        *INTOLERANCE_WORDS,
        *MEDICAL_WORDS,
        *ANAPHYLAXIS_WORDS,
        *CROSS_CONTAMINATION_WORDS,
        *(s for a in ALLERGENS for s in a.synonyms),
        *(s for d in DIETS for s in d.synonyms),
        *FOOD_TERMS,
        *_DIET_WORDS,
        *_CONDITION_WORDS,
        *_SYMPTOM_WORDS,
        *_MOBILITY_WORDS,
    )
)


def health_terms(text: str) -> list[str]:
    """Health or diet terms in the text (any of the 4 languages, accents and case ignored)."""
    return sorted({m.group(0) for m in _HEALTH_TERMS_RE.finditer(normalise_text(text))})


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
        elif not health_terms(quote):
            discarded.append(_discard(item, DiscardReason.NO_HEALTH_TERM))
        else:
            kind = _food_kind(item)
            if kind is None:
                kept.append(item)
            else:
                kept.append(item.model_copy(update={"kind": kind, "corrected_from": item.kind}))
    return kept, discarded
