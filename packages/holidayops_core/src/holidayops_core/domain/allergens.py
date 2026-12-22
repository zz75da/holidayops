"""Food allergen and diet reference data (versioned; sources in docs/allergens.md).

Codes:

- ``EU-1`` .. ``EU-14``: Regulation (EU) No 1169/2011, Annex II, in the Annex's order.
- ``US-*``: the 9 major food allergens of the US FDA (FALCPA 2004, FASTER Act 2021: sesame
  since 1 January 2023).
- ``CA-*``: Health Canada priority food allergens (plus gluten sources).

Synonyms are matched on accent-free, lower-cased text: plain terms as whole words with an
optional plural ending, terms ending in ``*`` as word prefixes (German compounds such as
"Erdnussallergie"), terms ending in ``!`` as exact words only (German "Ei", never "ein" or
"Eis"). Group words ("nuts", "shellfish") are matched on what is left once the specific
allergens are removed, so "tree nut" is not also read as "nut". The lists are not exhaustive:
an item may get no code.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from holidayops_core.domain.enums import DietCode

TAXONOMY_VERSION = "2026-12-22.2"  # .2: Open Food Facts synonyms

EU_ANNEX_II: dict[str, str] = {
    "EU-1": "cereals containing gluten (wheat, rye, barley, oats, spelt, kamut)",
    "EU-2": "crustaceans",
    "EU-3": "eggs",
    "EU-4": "fish",
    "EU-5": "peanuts",
    "EU-6": "soybeans",
    "EU-7": "milk (including lactose)",
    "EU-8": "nuts (tree nuts)",
    "EU-9": "celery",
    "EU-10": "mustard",
    "EU-11": "sesame seeds",
    "EU-12": "sulphur dioxide and sulphites (> 10 mg/kg or 10 mg/litre)",
    "EU-13": "lupin",
    "EU-14": "molluscs",
}
US_MAJOR: tuple[str, ...] = (
    "US-milk", "US-eggs", "US-fish", "US-crustacean-shellfish", "US-tree-nuts",
    "US-peanuts", "US-wheat", "US-soybeans", "US-sesame",
)  # fmt: skip
CA_PRIORITY: tuple[str, ...] = (
    "CA-eggs", "CA-milk", "CA-mustard", "CA-peanuts", "CA-crustaceans-molluscs", "CA-fish",
    "CA-sesame", "CA-soy", "CA-sulphites", "CA-tree-nuts", "CA-wheat-triticale", "CA-gluten",
)  # fmt: skip


@dataclass(frozen=True)
class Allergen:
    key: str
    codes: tuple[str, ...]
    synonyms: tuple[str, ...]  # en, fr, de, it (accent-free); "*" = prefix
    ambiguous: bool = False  # a group word ("nuts", "shellfish"): codes of every reading


BASE_ALLERGENS: tuple[Allergen, ...] = (
    Allergen("gluten", ("EU-1", "CA-gluten"), (
        "gluten", "barley", "rye", "oats", "spelt", "kamut",
        "orge", "seigle", "avoine", "epeautre",
        "gluten*", "gerste*", "roggen*", "hafer*", "dinkel*",
        "glutine", "orzo", "segale", "avena", "farro",
        "coeliac", "celiac", "coeliaque", "zoliakie*", "celiach*", "celiac*",
    )),
    Allergen("wheat", ("EU-1", "US-wheat", "CA-wheat-triticale", "CA-gluten"), (
        "wheat", "triticale", "ble", "froment", "weizen*", "frumento", "grano",
    )),
    Allergen("crustaceans", ("EU-2", "US-crustacean-shellfish", "CA-crustaceans-molluscs"), (
        "crustacean", "shrimp", "prawn", "crab", "lobster", "crayfish", "langoustine",
        "crustace", "crevette", "crabe", "homard", "langouste",
        "krebstier*", "krustentier*", "garnele*", "krabbe*", "hummer*", "shrimps",
        "crostace*", "gamber*", "granchi*", "aragost*", "scampi",
    )),
    Allergen("molluscs", ("EU-14", "CA-crustaceans-molluscs"), (
        "mollusc", "mollusk", "mussel", "oyster", "clam", "scallop", "squid", "octopus", "snail",
        "mollusque", "moule", "huitre", "palourde", "calamar", "poulpe", "escargot",
        "weichtier*", "muschel*", "auster*", "tintenfisch*", "schnecke*",
        "mollusc*", "cozze", "ostrich*", "vongol*", "calamar*", "polpo", "lumac*",
    )),
    Allergen(
        "shellfish",
        ("EU-2", "EU-14", "US-crustacean-shellfish", "CA-crustaceans-molluscs"),
        ("shellfish", "coquillage", "schalentier*", "frutti di mare", "fruits de mer"),
        ambiguous=True,
    ),
    Allergen(
        "seafood",
        ("EU-2", "EU-4", "EU-14", "US-crustacean-shellfish", "US-fish",
         "CA-crustaceans-molluscs", "CA-fish"),
        ("seafood", "meeresfrucht*", "produits de la mer"),
        ambiguous=True,
    ),
    Allergen("eggs", ("EU-3", "US-eggs", "CA-eggs"), (
        "egg", "oeuf", "œuf", "ei!", "eier*", "eiallerg*", "huhnerei*", "uovo", "uova",
    )),
    Allergen("fish", ("EU-4", "US-fish", "CA-fish"), (
        "fish", "poisson", "fisch*", "pesce", "pesci",
    )),
    Allergen("peanuts", ("EU-5", "US-peanuts", "CA-peanuts"), (
        "peanut", "groundnut", "arachide", "cacahuete", "cacahouete",
        "erdnuss*", "arachid*", "noccioline",
    )),
    Allergen("soy", ("EU-6", "US-soybeans", "CA-soy"), (
        "soy", "soya", "soybean", "soja*", "soia",
    )),
    Allergen("milk", ("EU-7", "US-milk", "CA-milk"), (
        "milk", "dairy", "lactose", "casein", "whey",
        "lait", "laitier*", "produits laitiers",
        "milch*", "laktose*", "molke*",
        "latte", "lattosio", "latticin*", "caseina",
    )),
    Allergen("tree_nuts", ("EU-8", "US-tree-nuts", "CA-tree-nuts"), (
        "tree nut", "almond", "hazelnut", "walnut", "cashew", "pecan", "pistachio",
        "macadamia", "brazil nut",
        "fruits a coque", "amande", "noisette", "noix", "pistache",
        "schalenfrucht*", "mandel*", "haselnuss*", "walnuss*", "cashew*", "pistazie*",
        "frutta a guscio", "mandorl*", "nocciol*", "anacard*", "pistacchi*", "noce", "noci",
    )),
    Allergen(
        "nuts",
        ("EU-5", "EU-8", "US-peanuts", "US-tree-nuts", "CA-peanuts", "CA-tree-nuts"),
        ("nut", "nuss*", "nusse*"),
        ambiguous=True,
    ),
    Allergen("celery", ("EU-9",), ("celery", "celeriac", "celeri", "sellerie*", "sedano")),
    Allergen("mustard", ("EU-10", "CA-mustard"), ("mustard", "moutarde", "senf*", "senape")),
    Allergen("sesame", ("EU-11", "US-sesame", "CA-sesame"), (
        "sesame", "tahini", "sesam*", "sesamo",
    )),
    Allergen("sulphites", ("EU-12", "CA-sulphites"), (
        "sulphite", "sulfite", "sulphur dioxide", "sulfit*", "solfit*",
    )),
    Allergen("lupin", ("EU-13",), ("lupin", "lupine*", "lupin*")),
)  # fmt: skip


# Extra synonyms from the Open Food Facts allergens taxonomy (ODbL 1.0, attribution and the
# list of what was added and excluded in the file; docs/allergens.md).
OFF_SYNONYMS_PATH = Path(__file__).with_name("allergen_synonyms_off.json")


def with_extra_synonyms(
    base: tuple[Allergen, ...], added: Mapping[str, Mapping[str, Sequence[str]]]
) -> tuple[Allergen, ...]:
    """``base`` with the ``added`` synonyms (key -> language -> terms) appended, unknown keys
    refused. Existing synonyms keep their order and precedence."""
    unknown = set(added) - {a.key for a in base}
    if unknown:
        raise ValueError(f"unknown allergen keys: {sorted(unknown)}")
    out = []
    for allergen in base:
        extra = [t for terms in added.get(allergen.key, {}).values() for t in terms]
        new = tuple(dict.fromkeys(t for t in extra if t not in allergen.synonyms))
        out.append(replace(allergen, synonyms=allergen.synonyms + new))
    return tuple(out)


def _off_synonyms() -> dict[str, dict[str, list[str]]]:
    data = json.loads(OFF_SYNONYMS_PATH.read_text(encoding="utf-8"))
    added: dict[str, dict[str, list[str]]] = data["added"]
    return added


ALLERGENS: tuple[Allergen, ...] = with_extra_synonyms(BASE_ALLERGENS, _off_synonyms())

# Words for the class of the need (accent-free; "*" = prefix).
ALLERGY_WORDS = ("allerg*", "anaphyla*", "anaphylakt*", "anafila*", "epipen", "epi-pen")
INTOLERANCE_WORDS = ("intoleran*", "unvertraglich*", "intolleran*", "sensitivity")
MEDICAL_WORDS = (
    "coeliac", "celiac", "cœliaque", "coeliaque", "zoliakie", "celiachia", "celiaco",
    "celiaca", "pku", "phenylketonur*", "phenylcetonur*", "fenilchetonur*", "diabet*",
)  # fmt: skip
ANAPHYLAXIS_WORDS = (
    "anaphyla*", "anaphylakt*", "anafila*", "epipen", "epi-pen", "adrenaline pen",
    "adrenaline auto-injector", "auto-injector", "epinephrine", "breathing difficult*",
    "difficulty breathing", "can't breathe", "throat swell*",
    "stylo d'adrenaline", "stylo adrenaline", "adrenaline", "difficultes respiratoires",
    "difficulte a respirer", "choc anaphylactique",
    "adrenalin*", "notfallset", "atemnot", "atembeschwerden",
    "penna di adrenalina", "adrenalina", "difficolta respiratori*", "difficolta a respirare",
)  # fmt: skip
CROSS_CONTAMINATION_WORDS = (
    "trace", "traces", "cross-contamination", "cross contamination", "cross-contact",
    "cross contact", "may contain",
    "meme une trace", "contamination croisee",
    "spuren", "spur", "kreuzkontamination*",
    "tracce", "traccia", "contaminazione crociata",
)  # fmt: skip


@dataclass(frozen=True)
class Diet:
    code: DietCode
    synonyms: tuple[str, ...]
    implications: str  # shown in the F&B task (operational, no personal data)
    certified: bool = False  # certified products: lead time to remote camps


# Order = precedence when one quote names several regimes (the stricter first).
DIETS: tuple[Diet, ...] = (
    Diet(DietCode.VEGAN, ("vegan*", "vegetalien*", "plant-based"),
         "vegan: no animal products (no meat, fish, dairy, eggs or honey)"),
    Diet(DietCode.KOSHER, ("kosher", "casher", "cacher", "kasher", "koscher"),
         "kosher: certified meat, no pork or shellfish, meat and dairy kept separate, sealed "
         "certified meals may be required, no alcohol in cooking", certified=True),
    Diet(DietCode.HALAL, ("halal",),
         "halal: certified meat, no pork, no alcohol in cooking", certified=True),
    Diet(DietCode.PESCATARIAN, ("pescatarian*", "pescetarian*", "pescetarien*",
                                "pescetarier*", "pescetarisch*"),
         "pescatarian: no meat; fish and seafood allowed"),
    Diet(DietCode.VEGETARIAN, ("vegetarian*", "vegetarien*", "vegetarisch*", "vegetarier*"),
         "vegetarian (lacto-ovo): no meat or fish; dairy and eggs allowed"),
    Diet(DietCode.NO_PORK, ("no pork", "without pork", "don't eat pork", "pork-free",
                            "sans porc", "pas de porc", "kein schweinefleisch",
                            "ohne schwein*", "kein schwein*", "senza maiale", "niente maiale",
                            "no maiale"),
         "no pork: no pork or pork products (lard, gelatine, ham, bacon)"),
    Diet(DietCode.NO_BEEF, ("no beef", "without beef", "don't eat beef", "sans boeuf",
                            "sans bœuf", "pas de boeuf", "kein rindfleisch", "ohne rind*",
                            "senza manzo", "niente manzo", "no manzo"),
         "no beef: no beef or beef products"),
    Diet(DietCode.NO_ALCOHOL, ("no alcohol", "alcohol-free", "without alcohol",
                               "don't drink alcohol", "sans alcool", "pas d'alcool",
                               "kein alkohol", "ohne alkohol", "senza alcol", "niente alcol",
                               "analcolic*"),
         "no alcohol: none served and none in cooking"),
)  # fmt: skip
OTHER_DIET_IMPLICATION = "other dietary regime: read the guest's wording"

# Strictness cues. Flexible cues are matched first and removed, so "not strict" is flexible.
FLEXIBLE_WORDS = (
    "if possible", "where possible", "when possible", "preferably", "is fine", "-style",
    "style is fine", "flexible", "not strict*", "not too strict", "relaxed",
    "si possible", "de preference", "dans la mesure du possible", "pas strict*",
    "wenn moglich", "moglichst", "nach moglichkeit", "flexibel", "nicht streng*",
    "nicht so streng",
    "se possibile", "possibilmente", "flessibil*", "non rigoros*", "non strett*",
)  # fmt: skip
STRICT_WORDS = (
    "strict*", "certified", "certification", "glatt", "mehadrin", "zabiha*",
    "strictement", "certifie*",
    "streng*", "strikt*", "zertifiz*",
    "rigoros*", "strett*", "certificat*",
)  # fmt: skip
# Lead times for certified products are reference data in the database (ops.diet_lead_time),
# edited by Purchasing; migration 0003 seeds placeholders marked as assumptions.
