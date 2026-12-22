"""Open Food Facts synonyms: attribution, review and how they extend the allergen lexicon."""

import json

import pytest

from holidayops_core.domain import allergens
from holidayops_core.extraction.enrichment import allergen_codes, normalise_text

DATA = json.loads(allergens.OFF_SYNONYMS_PATH.read_text(encoding="utf-8"))


def test_the_file_carries_licence_attribution_and_review() -> None:
    assert DATA["license"] == "ODbL-1.0"
    assert "Open Food Facts" in DATA["attribution"]
    assert "Open Database License" in DATA["attribution"]
    assert DATA["excluded"], "the hand review records what was left out and why"
    added = {t for by_lang in DATA["added"].values() for terms in by_lang.values() for t in terms}
    assert not added & set(DATA["excluded"])
    assert all(t == normalise_text(t) for t in added)  # stored normalised


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Allergic to salmon and tuna", "EU-4"),
        ("allergie au saumon", "EU-4"),
        ("Lachsallergie? no: allergisch gegen Lachs", "EU-4"),
        ("intolérance au fromage blanc", "EU-7"),
        ("Allergie gegen Eigelb", "EU-3"),
        ("allergic to cuttlefish", "EU-14"),
        ("allergique aux écrevisses", "EU-2"),
        ("allergic to pecan, Pekannüsse", "EU-8"),
    ],
)
def test_added_synonyms_give_codes(text: str, code: str) -> None:
    assert code in allergen_codes(text)[0]


@pytest.mark.parametrize(
    "text",
    [
        "au lieu de la chambre double",  # "lieu" (a fish) excluded
        "Colin will arrive late",  # "colin" excluded
        "a cream carpet and a bleu door",
        "payment COD on arrival",
        "the sole occupant of the room",
    ],
)
def test_excluded_words_give_no_code(text: str) -> None:
    assert allergen_codes(text)[0] == []


def test_base_synonyms_keep_their_order_and_unknown_keys_are_refused() -> None:
    base = {a.key: a for a in allergens.BASE_ALLERGENS}
    for allergen in allergens.ALLERGENS:
        assert allergen.synonyms[: len(base[allergen.key].synonyms)] == base[allergen.key].synonyms
        assert len(set(allergen.synonyms)) == len(allergen.synonyms)
    with pytest.raises(ValueError, match="unknown allergen keys"):
        allergens.with_extra_synonyms(allergens.BASE_ALLERGENS, {"unobtainium": {"en": ["x"]}})
    same = allergens.with_extra_synonyms(allergens.BASE_ALLERGENS, {"fish": {"en": ["fish"]}})
    assert same == allergens.BASE_ALLERGENS
