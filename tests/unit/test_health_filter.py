"""Health post-filter: set aside placeholders and "no health need", never requirements."""

import json
from datetime import date
from typing import Any

import pytest

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.domain.enums import HealthKind, Severity
from holidayops_core.evaluation.metrics import score_email, summarise
from holidayops_core.extraction.alignment import MatchKind
from holidayops_core.extraction.extractor import CampRef, EmailText, ExtractionOutcome, Extractor
from holidayops_core.extraction.health_filter import (
    DiscardReason,
    filter_health,
    health_terms,
    is_placeholder,
    states_absence,
)
from holidayops_core.extraction.lexicon import food_terms
from holidayops_core.extraction.llm import FakeLLMClient
from holidayops_core.extraction.schema import ExtractionResult, HealthItemResult
from holidayops_core.rules.engine import CampInfo, FindingLevel, evaluate
from holidayops_core.synthetic.emails import GoldEmail

# ------------------------------------------------------------------ absence (set aside)
ABSENCE = [
    # en
    "No allergies or special diets in our group.",
    "no allergies",
    "We don't have any allergies.",
    "We don\u2019t have any food allergies.",
    "No dietary restrictions.",
    "no known allergies or intolerances",
    "Not allergic to anything.",
    "No special requirements.",
    # fr
    "Aucune allergie ni régime particulier dans le groupe.",
    "Nous n'avons pas d'allergies.",
    "nous n\u2019avons aucune allergie connue",
    "pas de régime particulier",
    "aucune allergie",  # typed without accents or with them, same result
    # de
    "Keine Allergien oder besonderen Diäten in unserer Gruppe.",
    "wir haben keine Unverträglichkeiten",
    "keine besonderen Ernährungswünsche",
    "keine Allergien",
    # it
    "Nessuna allergia né dieta particolare nel gruppo.",
    "non abbiamo allergie",
    "nessuna esigenza alimentare",
    "Nessuna intolleranza.",
]

# ------------------------------------------------------------------ requirements (always kept)
REQUIREMENTS = [
    "no nuts please",
    "No gluten please",
    "strictly no pork",
    "nut-free meals",
    "gluten-free diet",
    "sans lactose",
    "pas de gluten",
    "sans porc, merci",
    "keine Nüsse",
    "ohne Laktose bitte",
    "senza lattosio",
    "niente glutine",
    # absence + a specific need in the same quote: the need wins
    "No allergies, but Tom is vegetarian.",
    "Il n'a pas d'allergie aux arachides mais au sésame.",
    "not allergic to peanuts but to shellfish",
    # real needs that merely contain a negation word
    "Mia has a severe peanut allergy",
    "does not tolerate lactose",
    "He cannot eat sesame (no seeds at all).",
]


@pytest.mark.parametrize("quote", ABSENCE)
def test_statements_of_no_health_need_are_absences(quote: str) -> None:
    assert states_absence(quote)


@pytest.mark.parametrize("quote", REQUIREMENTS)
def test_requirements_are_never_absences(quote: str) -> None:
    assert not states_absence(quote)


@pytest.mark.parametrize("quote", ["unknown", "None mentioned", "no data", "N/A.", "aucune", "-"])
def test_placeholders(quote: str) -> None:
    assert is_placeholder(quote)


@pytest.mark.parametrize("quote", ["peanut", "vegetarian", "no nuts", "Mia"])
def test_real_quotes_are_not_placeholders(quote: str) -> None:
    assert not is_placeholder(quote)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nutrition and fishing trips", []),  # word boundaries: no "nut", no "fish"
        ("Erdnussallergie", ["erdnuss"]),
        ("celiachia", ["celiac"]),
        ("Œufs interdits", ["œufs"]),
        ("vegetariens", ["vegetarien"]),  # marked stem
    ],
)
def test_food_terms_match_whole_words_or_marked_stems(text: str, expected: list[str]) -> None:
    assert food_terms(text) == expected


# ------------------------------------------------------------------ filter_health
def _item(quote: str, kind: HealthKind = HealthKind.ALLERGY, **extra: Any) -> HealthItemResult:
    grounded = {"match": MatchKind.EXACT, "start": 0, "end": len(quote), "confidence": 1.0}
    grounded.update(extra)
    return HealthItemResult(
        kind=kind, label="x", severity=Severity.UNKNOWN, quote=quote, **grounded
    )


def test_filter_sets_items_aside_with_a_reason_and_keeps_needs() -> None:
    items = [
        _item("Mia has a severe peanut allergy"),
        _item("no data", match=MatchKind.NONE, start=None, end=None, confidence=0.0),
        _item("unknown"),
        _item("no allergies or special diets in our group"),
        _item("no nuts please", HealthKind.DIETARY_PREFERENCE),
    ]
    kept, discarded = filter_health(items)
    assert [k.quote for k in kept] == ["Mia has a severe peanut allergy", "no nuts please"]
    assert [(d.quote, d.reason) for d in discarded] == [
        ("no data", DiscardReason.QUOTE_NOT_FOUND),
        ("unknown", DiscardReason.PLACEHOLDER),
        ("no allergies or special diets in our group", DiscardReason.STATES_ABSENCE),
    ]
    assert all(k.corrected_from is None for k in kept)


@pytest.mark.parametrize(
    ("quote", "kind"),
    [
        ("James is lactose intolerant", HealthKind.INTOLERANCE),
        ("Tom has a shellfish allergy", HealthKind.ALLERGY),
        ("carries an EpiPen for peanuts", HealthKind.ALLERGY),
    ],
)
def test_food_filed_as_mobility_is_reclassified(quote: str, kind: HealthKind) -> None:
    kept, discarded = filter_health([_item(quote, HealthKind.MOBILITY)])
    assert not discarded
    assert kept[0].kind is kind
    assert kept[0].corrected_from is HealthKind.MOBILITY


# ------------------------------------------------------------------ no health term (log #52)
# Room complaints the model filed as health items on real hotel emails, and look-alike words.
COMPLAINTS = [
    "bathroom floor wet near shower",
    "the air conditioning unit in my room makes a loud rattling noise",
    "a used razor blade",
    "pillowcases on two of the pillows have some light yellow stains",
    "locked out of my assigned room",
    "Wi-Fi dropped every hour",
    "the window blind is broken",
    "the room felt cramped",
    "freshly painted walls, strong smell",
    "a breathtaking view, but noisy",
    "le matelas gonflable est percé",
    "la douche ne marche pas",
    "wir gehen morgen früh",
    "il materassino gonfiabile è rotto",
    "the pressure in the shower is weak",
]
# Real needs named without the word "allergy" (4 languages): all must be kept.
NEEDS_WITHOUT_ALLERGY_WORD = [
    "sesame",  # ood-017
    "he cannot eat anything with sesame",
    "breathing difficulty after shellfish",
    "she breaks out in hives",
    "Atemnot",
    "Nesselsucht nach dem Essen",
    "urticaire",
    "gonfiore alle labbra",
    "throat swelling",
    "my father uses a wheelchair",
    "uses a walking frame",
    "fauteuil roulant",
    "Rollstuhl",
    "sedia a rotelle",
    "my mother has a bad knee and can't manage long walks",
    "type 1 diabetic",
    "asthma, carries an inhaler",
    "enceinte de sept mois",
    "ich bin schwanger",
    "sono incinta",
    "épileptique",
    "strictly halal",
    "kosher meals",
    "vegan",
    "sans gluten",
    "dairy-free",
    "traces matter",
    "EpiPen",
]


@pytest.mark.parametrize("quote", COMPLAINTS)
def test_quotes_without_a_health_term_are_set_aside(quote: str) -> None:
    kept, discarded = filter_health([_item(quote)])
    assert not kept
    assert [d.reason for d in discarded] == [DiscardReason.NO_HEALTH_TERM]
    assert discarded[0].quote == quote  # set aside with its data, never deleted


@pytest.mark.parametrize("quote", NEEDS_WITHOUT_ALLERGY_WORD)
def test_real_needs_without_the_word_allergy_are_kept(quote: str) -> None:
    assert health_terms(quote), quote
    kept, discarded = filter_health([_item(quote)])
    assert len(kept) == 1 and not discarded


def test_no_health_term_item_naming_a_food_in_its_label_is_a_blocker() -> None:
    # Quote without a health term, but the label names a food: may be a real need (R013).
    outcome = _extract({**_health("2 adults"), "label": "peanut"})
    assert [d.reason for d in outcome.result.discarded_health] == ["no_health_term"]
    findings = [f for f in _rules(outcome.result, outcome.source).findings if f.code == "R013"]
    assert [f.level for f in findings] == [FindingLevel.BLOCKER]
    assert "peanut" not in findings[0].message


def test_real_mobility_need_is_untouched() -> None:
    kept, _ = filter_health([_item("my father uses a wheelchair", HealthKind.MOBILITY)])
    assert kept[0].kind is HealthKind.MOBILITY
    assert kept[0].corrected_from is None


# ------------------------------------------------------------------ extractor, payload, rules
EMAIL = EmailText(
    subject="Booking",
    body=(
        "Hello, 2 adults at Southern Cross Kookaburra Point Resort. "
        "No allergies or special diets in our group."
    ),
    received_on=date(2027, 1, 10),
    language="en",
)


def _answer(health: list[dict[str, Any]]) -> str:
    null = {"value": None, "quote": None}
    return json.dumps(
        {
            "category": null, "client_name": null, "camp_code": null, "check_in": null,
            "check_out": null, "adults": {"value": 2, "quote": "2 adults"}, "children": null,
            "dossier_reference": null, "health": health,
        }
    )  # fmt: skip


def _health(quote: str, kind: str = "allergy") -> dict[str, Any]:
    return {"kind": kind, "label": "x", "severity": "unknown", "traveller": None, "quote": quote}


def _extract(*health: dict[str, Any]) -> ExtractionOutcome:
    client = FakeLLMClient([_answer(list(health))])
    return Extractor(client, [CampRef(c.code, c.name) for c in CAMPS]).run(EMAIL)


def test_extractor_stores_discarded_items_and_the_payload_keeps_them() -> None:
    outcome = _extract(_health("no data"), _health("No allergies or special diets in our group."))
    result = outcome.result
    assert result.health == []
    assert [d.reason for d in result.discarded_health] == ["quote_not_found", "states_absence"]
    payload = result.to_payload()
    assert payload["health"] == []
    assert [d["reason"] for d in payload["discarded_health"]] == [
        "quote_not_found",
        "states_absence",
    ]


def _rules(result: ExtractionResult, source: str) -> Any:
    return evaluate(result, source, {"KOP": CampInfo("KOP", "Kookaburra Point")}, date(2027, 1, 10))


def test_discarded_items_raise_a_warning_without_health_details() -> None:
    outcome = _extract(_health("unknown"), _health("No allergies or special diets in our group."))
    findings = [f for f in _rules(outcome.result, outcome.source).findings if f.code == "R013"]
    assert len(findings) == 1
    assert findings[0].level is FindingLevel.WARNING
    assert "2 health item(s)" in findings[0].message
    assert "quote_not_found" in findings[0].message  # "unknown" is not in the email
    assert "states_absence" in findings[0].message


def test_discarded_item_naming_a_food_is_a_blocker() -> None:
    # A misquoted real allergy (quote not in the email) must not slip through as a warning.
    outcome = _extract(_health("severe peanut allergy"))
    assert outcome.result.discarded_health[0].reason == "quote_not_found"
    findings = [f for f in _rules(outcome.result, outcome.source).findings if f.code == "R013"]
    assert findings[0].level is FindingLevel.BLOCKER
    assert "peanut" not in findings[0].message


def test_kind_correction_is_reported() -> None:
    body = "Hello, 2 adults. James is lactose intolerant."
    email = EmailText("Booking", body, date(2027, 1, 10), "en")
    client = FakeLLMClient([_answer([_health("James is lactose intolerant", "mobility")])])
    outcome = Extractor(client, [CampRef(c.code, c.name) for c in CAMPS]).run(email)
    assert outcome.result.health[0].kind is HealthKind.INTOLERANCE
    codes = _rules(outcome.result, outcome.source).codes()
    assert "R014" in codes


# ------------------------------------------------------------------ metrics: the filter's cost
def test_metrics_count_discarded_items_and_real_ones_lost() -> None:
    source = "Subject: Booking\n\nHello. Mia has a severe peanut allergy."
    quote = "Mia has a severe peanut allergy"
    gold = GoldEmail(
        id="t-1", split="dev", language="en", received_on="2027-01-10", sender="a@b.test",
        subject="Booking", body="Hello. Mia has a severe peanut allergy.",
        fields={n: {"value": None, "quote": None} for n in (
            "category", "client_name", "camp_code", "check_in", "check_out", "adults",
            "children", "dossier_reference")},
        health=[{"kind": "allergy", "label": "peanut", "severity": "severe",
                 "traveller": "Mia", "quote": quote}],
        tags=[],
    )  # fmt: skip
    start = source.index(quote)
    placeholder = _item("unknown", match=MatchKind.NONE, start=None, end=None)
    discarded = [
        *filter_health([placeholder])[1],
        filter_health([_item("no allergies")])[1][0].model_copy(
            update={"start": start, "end": start + len(quote)}
        ),  # simulate the filter wrongly setting aside the real item
    ]
    result = ExtractionResult(model="m", discarded_health=discarded)
    score = score_email(gold, ExtractionOutcome(source, result))
    assert score.health_discarded == 2
    assert score.health_discarded_gold == 1
    assert score.health_found == 0
    summary = summarise([score])
    assert (summary.health_discarded, summary.health_discarded_gold) == (2, 1)
