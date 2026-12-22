"""Quote alignment: exact, normalized, fuzzy and not-found tiers, offsets in code points."""

import pytest

from holidayops_core.extraction.alignment import (
    MIN_FUZZY_LENGTH,
    NOT_FOUND,
    MatchKind,
    align,
    nfc,
)

SOURCE = nfc(
    "Bonjour,\n\nNous souhaitons réserver au Southern Cross Kookaburra Point Resort "
    "du 12 au 16 mars 2027.\n"
    "Élodie est cœliaque, sans gluten strict.   Merci d\u2019avance !"
)


def _span(start: int | None, end: int | None) -> str:
    assert start is not None
    assert end is not None
    return SOURCE[start:end]


def test_exact_match_returns_code_point_offsets() -> None:
    a = align("Élodie est cœliaque", SOURCE)
    assert a.kind is MatchKind.EXACT
    assert a.score == 1.0
    assert _span(a.start, a.end) == "Élodie est cœliaque"


def test_decomposed_quote_is_nfc_normalised_first() -> None:
    decomposed = "E\u0301lodie est cœliaque"  # "É" as E + combining acute
    a = align(decomposed, SOURCE)
    assert a.kind is MatchKind.EXACT
    assert _span(a.start, a.end) == "Élodie est cœliaque"


@pytest.mark.parametrize(
    ("quote", "expected"),
    [
        ("NOUS SOUHAITONS RÉSERVER", "Nous souhaitons réserver"),
        ("sans gluten strict. Merci", "sans gluten strict.   Merci"),
        ("Merci d'avance", "Merci d\u2019avance"),
    ],
)
def test_normalized_match_folds_case_spaces_and_typography(quote: str, expected: str) -> None:
    a = align(quote, SOURCE)
    assert a.kind is MatchKind.NORMALIZED
    assert a.score == 1.0
    assert _span(a.start, a.end) == expected


def test_fuzzy_match_tolerates_a_typo() -> None:
    a = align("Southern Cros Kookaburra Point Resort", SOURCE)  # one letter missing
    assert a.kind is MatchKind.FUZZY
    assert 0.85 <= a.score < 1.0
    assert "Kookaburra Point Resort" in _span(a.start, a.end)


def test_paraphrase_is_not_found() -> None:
    assert align("we would like to stay at the crater", SOURCE) == NOT_FOUND


def test_short_quotes_never_match_fuzzily() -> None:
    short = "x" * (MIN_FUZZY_LENGTH - 1)
    assert align(short, SOURCE).kind is MatchKind.NONE
    assert align("13", SOURCE).kind is MatchKind.NONE
    assert align("12", SOURCE).kind is MatchKind.EXACT


def test_threshold_is_respected() -> None:
    assert align("Savana Kookaburra Point Resort", SOURCE, threshold=0.99).kind is MatchKind.NONE


@pytest.mark.parametrize("quote", ["", "   ", "\n"])
def test_empty_quote_is_not_found(quote: str) -> None:
    assert not align(quote, SOURCE).found


def test_empty_source_is_not_found() -> None:
    assert align("anything", "") == NOT_FOUND


def test_offsets_hold_after_emoji_and_accents() -> None:
    source = nfc("🦁 Grüße aus München: wir möchten im Boab Resort buchen")
    a = align("Boab Resort", source)
    assert a.start is not None
    assert source[a.start : a.end] == "Boab Resort"
