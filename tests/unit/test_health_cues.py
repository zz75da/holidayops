"""Sentence-level health cues and the R009 safety net built on them."""

from datetime import date

from holidayops_core.domain.enums import HealthKind, Severity
from holidayops_core.extraction.health_cues import HealthCue, health_cues, sentences, uncovered
from holidayops_core.extraction.schema import ExtractionResult, HealthItemResult, MatchKind
from holidayops_core.rules.engine import CampInfo, FindingLevel, evaluate

CAMPS = {"KOP": CampInfo("KOP", "Kookaburra Point Resort")}
TODAY = date(2027, 1, 10)


def _item(source: str, quote: str) -> HealthItemResult:
    start = source.index(quote)
    return HealthItemResult(
        kind=HealthKind.ALLERGY,
        label="x",
        severity=Severity.UNKNOWN,
        quote=quote,
        match=MatchKind.EXACT,
        confidence=1.0,
        start=start,
        end=start + len(quote),
    )


def _r009(source: str, *quotes: str) -> list[FindingLevel]:
    result = ExtractionResult(model="fake", health=[_item(source, q) for q in quotes])
    out = evaluate(result, source, CAMPS, TODAY)
    return [f.level for f in out.findings if f.code == "R009"]


def test_sentences_keep_offsets_and_skip_blanks() -> None:
    text = "Hello! \n\n  We arrive Monday. Two adults?\n"
    spans = sentences(text)
    assert [text[s:e] for s, e in spans] == ["Hello!", "We arrive Monday.", "Two adults?"]


def test_need_words_in_every_language_are_need_cues() -> None:
    for text in (
        "My wife is coeliac.",
        "Je suis allergique aux arachides.",
        "Mein Sohn hat eine Laktoseintoleranz.",
        "Mia figlia è vegana.",
        "He carries an EpiPen.",
    ):
        cues = health_cues(text)
        assert cues
        assert cues[0].need, text


def test_allergen_without_need_word_is_a_food_cue() -> None:
    cues = health_cues("Please, niente noci nel dolce.")
    assert cues == [HealthCue(0, 30, need=False)]


def test_sentence_without_cue_is_ignored() -> None:
    assert health_cues("We would like a room with a view. Arriving on 3 May.") == []


def test_uncovered_keeps_only_cues_no_span_overlaps() -> None:
    cues = [HealthCue(0, 10, True), HealthCue(20, 30, False)]
    assert uncovered(cues, [(5, 8)]) == [HealthCue(20, 30, False)]
    assert uncovered(cues, []) == cues


def test_second_need_missed_next_to_an_extracted_item_is_a_blocker() -> None:
    source = "My son is vegetarian. My husband has a severe shellfish allergy."
    assert _r009(source, "My son is vegetarian") == [FindingLevel.BLOCKER]
    assert _r009(source, "My son is vegetarian", "severe shellfish allergy") == []


def test_need_written_in_another_language_than_the_quote_is_a_blocker() -> None:
    # The model translated the quote, so the item was set aside and nothing covers the sentence.
    source = "Arriviamo il 3 maggio. Mio marito ha una grave allergia alle arachidi."
    assert _r009(source) == [FindingLevel.BLOCKER]


def test_allergen_named_without_need_word_is_a_warning() -> None:
    # "nuts" is also a generic health stem (a need cue); sesame is only an allergen name.
    assert _r009("Two adults. No sesame on the bread please.") == [FindingLevel.WARNING]


def test_clean_email_has_no_r009() -> None:
    assert _r009("We would like to book two nights at Kookaburra Point.") == []
