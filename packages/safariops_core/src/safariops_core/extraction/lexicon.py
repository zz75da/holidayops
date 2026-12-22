"""Small multilingual lexicon (EN/FR/DE/IT) shared by the checks and the synthetic generator.

Kept deliberately tiny: it backs deterministic sanity checks around the LLM (is the extracted
number really in the quote? does the email mention an allergy at all?), not the extraction.
"""

import re
import unicodedata

LANGUAGES = ("en", "fr", "de", "it")

NUMBER_WORDS: dict[str, dict[str, int]] = {
    "en": {
        "no": 0, "zero": 0, "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
        "twelve": 12, "couple": 2, "pair": 2,
    },
    "fr": {
        "aucun": 0, "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
        "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11,
        "douze": 12, "couple": 2,
    },
    "de": {
        "kein": 0, "keine": 0, "null": 0, "ein": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1,
        "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8,
        "neun": 9, "zehn": 10, "elf": 11, "zwölf": 12, "paar": 2,
    },
    "it": {
        "nessun": 0, "zero": 0, "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3,
        "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8, "nove": 9, "dieci": 10,
        "undici": 11, "dodici": 12, "coppia": 2,
    },
}  # fmt: skip

MONTHS: dict[str, tuple[str, ...]] = {
    "en": (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ),
    "fr": (
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    ),
    "de": (
        "Januar", "Februar", "März", "April", "Mai", "Juni",
        "Juli", "August", "September", "Oktober", "November", "Dezember",
    ),
    "it": (
        "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
        "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
    ),
}  # fmt: skip

# Stems that suggest health or dietary information. Over-inclusive on purpose: a hit with no
# extracted health item forces a human look (recall over precision for health data).
HEALTH_STEMS: tuple[str, ...] = (
    # en
    "allerg", "intoleran", "coeliac", "celiac", "gluten", "lactose", "peanut", "nut ",
    "nuts", "shellfish", "seafood", "vegan", "vegetarian", "halal", "kosher", "diabet",
    "epipen", "anaphyla", "wheelchair", "mobility", "dairy",
    # fr
    "allergie", "intolérance", "cœliaque", "coeliaque", "arachide", "cacahu", "fruits à coque",
    "crustacé", "fruits de mer", "végétarien", "végétalien", "fauteuil roulant", "sans porc",
    # de
    "allergisch", "unverträglich", "zöliakie", "erdnuss", "nüsse", "schalentier",
    "meeresfrücht", "vegetarisch", "rollstuhl", "laktose",
    # it
    "allergi", "intolleran", "celiach", "arachid", "frutta a guscio", "crostacei",
    "frutti di mare", "vegetarian", "sedia a rotelle", "lattosio",
)  # fmt: skip

_WORD = re.compile(r"\w+", re.UNICODE)


def fold(text: str) -> str:
    """Lower-case and NFC-normalise text for lexicon lookups."""
    return unicodedata.normalize("NFC", text).lower()


def numbers_in(text: str) -> set[int]:
    """Every integer written in digits or as a number word (any supported language)."""
    found = {int(m) for m in re.findall(r"\d+", text)}
    for word in _WORD.findall(fold(text)):
        for table in NUMBER_WORDS.values():
            if word in table:
                found.add(table[word])
    return found


def strip_accents(text: str) -> str:
    """Remove combining marks ("cœliaque" stays, "végétarien" -> "vegetarien")."""
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize(
        "NFC", "".join(c for c in decomposed if not unicodedata.combining(c))
    )


_HEALTH_STEMS_BARE = tuple(strip_accents(s) for s in HEALTH_STEMS)


def health_mentions(text: str) -> list[str]:
    """Health stems present in the text, accents ignored (people often type without them)."""
    folded = strip_accents(fold(text)) + " "
    return sorted({stem.strip() for stem in _HEALTH_STEMS_BARE if stem in folded})


# Specific foods, allergens and diets (accent-free). Unlike the generic words ("allergy",
# "diet"), these name an actual need: a quote containing one is never treated as "no health
# need", and a `mobility` item quoting one is a food item filed under the wrong kind.
# Whole words (an optional plural ending is accepted); a trailing "*" marks a stem.
FOOD_TERMS: tuple[str, ...] = (
    # en
    "gluten", "wheat", "lactose", "dairy", "milk", "peanut", "nut", "tree nut", "almond",
    "cashew", "hazelnut", "walnut", "pistachio", "sesame", "shellfish", "seafood", "fish",
    "crustacean", "prawn", "shrimp", "egg", "soy", "soya", "mustard", "celery", "lupin",
    "sulphite", "sulfite", "coeliac", "celiac", "vegan", "vegetarian", "pescatarian", "halal",
    "kosher", "pork", "beef", "meat", "alcohol",
    # fr
    "ble", "lait", "laitier*", "fromage", "arachide", "cacahuete", "noix", "noisette", "amande",
    "fruits a coque", "crustace", "fruits de mer", "poisson", "oeuf", "œuf", "soja",
    "moutarde", "celeri", "coeliaque", "cœliaque", "vegetarien*", "vegetalien*", "porc", "viande",
    # de
    "weizen", "laktose", "milch*", "erdnuss*", "nuss", "nusse", "mandel*", "haselnuss*", "sesam",
    "schalentier*", "meeresfrucht*", "fisch", "eier", "senf", "sellerie", "zoliakie",
    "vegetarisch*", "schwein*", "fleisch",
    # it
    "glutine", "frumento", "lattosio", "latte", "latticin*", "arachid*", "frutta a guscio",
    "nocciol*", "mandorl*", "sesamo", "crostace*", "frutti di mare", "pesce", "uova", "uovo",
    "soia", "senape", "sedano", "celiac*", "vegetarian*", "vegan*", "maiale", "carne",
)  # fmt: skip


def _term_pattern(term: str) -> str:
    bare = re.escape(strip_accents(term.rstrip("*")))
    return bare if term.endswith("*") else bare + r"(?:s|es|e|en|i|a)?\b"


_FOOD_RE = re.compile(r"\b(?:" + "|".join(_term_pattern(t) for t in FOOD_TERMS) + ")", re.UNICODE)


def food_terms(text: str) -> list[str]:
    """Specific food/allergen/diet terms in the text (accents and case ignored)."""
    return sorted({m.group(0) for m in _FOOD_RE.finditer(strip_accents(fold(text)))})
