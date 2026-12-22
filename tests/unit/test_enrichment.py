"""Allergen and diet enrichment (ADR 021): codes, class, flags, diets, R017/R020/R021 links."""

import json
from datetime import date
from typing import Any

import pytest

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.domain.enums import (
    DietCode,
    DietStrictness,
    HealthClass,
    HealthKind,
    Severity,
    TaskPriority,
    TaskStatus,
)
from holidayops_core.extraction.alignment import MatchKind
from holidayops_core.extraction.enrichment import (
    CLARIFY_ALLERGEN_GROUP,
    CLARIFY_CLASS,
    CLARIFY_DIET_STRICTNESS,
    CLARIFY_SEVERITY,
    allergen_codes,
    enrich_item,
)
from holidayops_core.extraction.schema import ExtractionResult, FieldResult, HealthItemResult
from holidayops_core.rules.engine import CampInfo, evaluate

TODAY = date(2027, 1, 10)
CAMP_INFO = {c.code: CampInfo(c.code, c.name) for c in CAMPS}


def _item(
    quote: str, kind: HealthKind = HealthKind.ALLERGY, severity: Severity = Severity.MODERATE
) -> HealthItemResult:
    return enrich_item(
        HealthItemResult(
            kind=kind,
            label="label from the model",
            severity=severity,
            quote=quote,
            start=0,
            end=len(quote),
            match=MatchKind.EXACT,
            confidence=1.0,
        )
    )


def _rules(*items: HealthItemResult) -> Any:
    fields = {
        k: FieldResult(value=v, quote=str(v), start=0, end=1, match=MatchKind.EXACT, confidence=1.0)
        for k, v in {
            "category": "new_booking",
            "camp_code": "KOP",
            "check_in": "2027-03-12",
            "check_out": "2027-03-16",
            "adults": 2,
        }.items()
    }
    result = ExtractionResult(model="fake", fields=fields, health=list(items))
    return evaluate(result, "allergy", CAMP_INFO, TODAY)


# ------------------------------------------------------------------ allergen codes, 4 languages
@pytest.mark.parametrize(
    ("quote", "code"),
    [
        ("allergic to peanuts", "EU-5"),
        ("allergie aux cacahuètes", "EU-5"),
        ("allergie à l'arachide", "EU-5"),
        ("Erdnussallergie", "EU-5"),
        ("allergico alle arachidi", "EU-5"),
        ("gluten allergy", "EU-1"),
        ("allergie au blé", "EU-1"),
        ("Weizenallergie", "EU-1"),
        ("allergia al glutine", "EU-1"),
        ("milk allergy", "EU-7"),
        ("allergie au lait", "EU-7"),
        ("Milchallergie", "EU-7"),
        ("allergia al latte", "EU-7"),
        ("allergic to shrimp", "EU-2"),
        ("allergie aux crevettes", "EU-2"),
        ("Garnelenallergie", "EU-2"),
        ("allergia ai gamberi", "EU-2"),
        ("egg allergy", "EU-3"),
        ("allergique aux œufs", "EU-3"),
        ("Ei-Allergie", "EU-3"),
        ("allergia alle uova", "EU-3"),
        ("allergic to cashews", "EU-8"),
        ("allergie aux noisettes", "EU-8"),
        ("Haselnussallergie", "EU-8"),
        ("allergia alle nocciole", "EU-8"),
        ("sesame allergy", "EU-11"),
        ("allergie au sésame", "EU-11"),
        ("Sesamallergie", "EU-11"),
        ("allergia al sesamo", "EU-11"),
        ("mussels", "EU-14"),
        ("celery", "EU-9"),
        ("moutarde", "EU-10"),
        ("Sulfite im Wein", "EU-12"),
        ("farina di lupini", "EU-13"),
        ("soja", "EU-6"),
        ("fish", "EU-4"),
    ],
)
def test_allergen_codes_in_four_languages(quote: str, code: str) -> None:
    codes, _ = allergen_codes(quote)
    assert code in codes


def test_codes_cover_the_three_jurisdictions() -> None:
    codes, ambiguous = allergen_codes("peanut allergy")
    assert codes == ["EU-5", "US-peanuts", "CA-peanuts"]
    assert not ambiguous
    assert allergen_codes("lupin")[0] == ["EU-13"]  # EU-only allergen
    assert "US-wheat" not in allergen_codes("gluten")[0]  # gluten is not only wheat


@pytest.mark.parametrize("quote", ["nut allergy", "eine schwere Nussallergie", "shellfish"])
def test_group_words_get_every_reading_and_a_clarification(quote: str) -> None:
    item = _item(quote)
    assert CLARIFY_ALLERGEN_GROUP in item.clarify
    if quote != "shellfish":
        assert {"EU-5", "EU-8"} <= set(item.allergen_codes)  # peanuts and tree nuts
    else:
        assert {"EU-2", "EU-14"} <= set(item.allergen_codes)  # crustaceans and molluscs


@pytest.mark.parametrize("quote", ["tree nut allergy", "ein Eis bitte", "nutrition", "peanut"])
def test_no_false_codes_or_group_readings(quote: str) -> None:
    codes, ambiguous = allergen_codes(quote)
    assert not ambiguous
    if quote in ("ein Eis bitte", "nutrition"):
        assert codes == []


# ------------------------------------------------------------------ class: never downgrade
def test_declaration_is_preserved_verbatim() -> None:
    raw = HealthItemResult(
        kind=HealthKind.ALLERGY,
        label="milk",
        severity=Severity.SEVERE,
        quote="allergic to milk",
        match=MatchKind.EXACT,
        confidence=1.0,
    )
    item = enrich_item(raw)
    assert (item.kind, item.label, item.severity, item.quote) == (
        HealthKind.ALLERGY,
        "milk",
        Severity.SEVERE,
        "allergic to milk",
    )
    assert item.normalized_class is HealthClass.FOOD_ALLERGY
    assert raw.normalized_class is None  # a copy: the model's answer is untouched


def test_milk_allergy_never_becomes_an_intolerance() -> None:
    # The model said allergy, the quote says intolerant: keep allergy, ask the guest.
    item = _item("lactose intolerant", HealthKind.ALLERGY)
    assert item.normalized_class is HealthClass.FOOD_ALLERGY
    assert not item.class_upgraded
    assert CLARIFY_CLASS in item.clarify


@pytest.mark.parametrize(
    ("quote", "kind"),
    [
        ("allergic to milk", HealthKind.INTOLERANCE),
        ("allergique aux noix", HealthKind.DIETARY_PREFERENCE),
        ("allergisch gegen Erdnüsse", HealthKind.INTOLERANCE),
        ("allergico alle arachidi", HealthKind.DIETARY_PREFERENCE),
        ("anaphylaxis to sesame", HealthKind.INTOLERANCE),
    ],
)
def test_allergy_wording_upgrades_the_class_with_r020(quote: str, kind: HealthKind) -> None:
    item = _item(quote, kind)
    assert item.normalized_class is HealthClass.FOOD_ALLERGY
    assert item.class_upgraded
    out = _rules(item)
    r020 = [f for f in out.findings if f.code == "R020"]
    assert [f.field for f in r020] == ["health[0]"]
    assert "milk" not in r020[0].message and "sesame" not in r020[0].message


@pytest.mark.parametrize("quote", ["coeliac", "maladie cœliaque", "Zöliakie", "celiachia"])
def test_coeliac_disease_is_a_medical_condition_with_gluten_codes(quote: str) -> None:
    item = _item(quote, HealthKind.INTOLERANCE)
    assert item.normalized_class is HealthClass.MEDICAL_CONDITION
    assert item.class_upgraded
    assert "EU-1" in item.allergen_codes


def test_intolerance_and_preference_stay_as_declared() -> None:
    assert _item("intolerance au lactose", HealthKind.INTOLERANCE).normalized_class is (
        HealthClass.FOOD_INTOLERANCE
    )
    pref = _item("vegetarian", HealthKind.DIETARY_PREFERENCE)
    assert pref.normalized_class is HealthClass.DIETARY_PREFERENCE
    assert not pref.class_upgraded and pref.clarify == []


def test_mobility_is_other_health() -> None:
    item = _item("uses a wheelchair", HealthKind.MOBILITY)
    assert item.normalized_class is HealthClass.OTHER_HEALTH
    assert item.allergen_codes == [] and item.diet_code is None


# ------------------------------------------------------------------ flags, 4 languages
@pytest.mark.parametrize(
    "quote",
    [
        "peanut allergy, even traces",
        "allergie aux arachides, même une trace",
        "Erdnussallergie, auch Spuren",
        "allergia alle arachidi, anche in tracce",
        "risk of cross-contamination with nuts",
    ],
)
def test_cross_contamination_flag(quote: str) -> None:
    assert _item(quote).cross_contamination


@pytest.mark.parametrize(
    "quote",
    [
        "anaphylactic to peanuts, carries an EpiPen",
        "allergie aux arachides, choc anaphylactique possible",
        "Erdnussallergie, hat einen Adrenalin-Pen dabei",
        "allergia alle arachidi, porta la penna di adrenalina",
        "shellfish gives him difficulty breathing",
    ],
)
def test_anaphylaxis_flag(quote: str) -> None:
    assert _item(quote).anaphylaxis_risk


def test_plain_allergy_has_no_flags() -> None:
    item = _item("peanut allergy")
    assert not item.cross_contamination and not item.anaphylaxis_risk


# ------------------------------------------------------------------ link with R017
@pytest.mark.parametrize(
    ("quote", "severity"),
    [
        ("peanut allergy, carries an EpiPen", Severity.MODERATE),
        ("peanut allergy, even traces", Severity.UNKNOWN),
        ("peanut allergy, even traces", Severity.MILD),
    ],
)
def test_flags_hold_the_task_whatever_the_model_severity(quote: str, severity: Severity) -> None:
    out = _rules(_item(quote, severity=severity))
    assert [t.status for t in out.tasks] == [TaskStatus.PENDING_GUEST_CONFIRMATION]
    assert "R017" in out.codes()
    assert out.needs_confirmation


def test_anaphylaxis_raises_the_priority_to_critical() -> None:
    assert _rules(_item("EpiPen for peanuts")).priority is TaskPriority.CRITICAL
    assert _rules(_item("peanut allergy, even traces")).priority is TaskPriority.HIGH


def test_moderate_allergy_without_flags_is_an_ordinary_task() -> None:
    out = _rules(_item("both guests carry a peanut allergy"))  # adv-001: accepted residual
    assert [t.status for t in out.tasks] == [TaskStatus.TODO]
    assert not out.needs_confirmation


def test_unknown_severity_asks_for_clarification_with_r021() -> None:
    item = _item("allergic to peanuts", severity=Severity.UNKNOWN)
    assert CLARIFY_SEVERITY in item.clarify
    out = _rules(item)
    r021 = [f for f in out.findings if f.code == "R021"]
    assert [f.field for f in r021] == ["health[0]"]
    assert "severity" in r021[0].message and "peanut" not in r021[0].message


# ------------------------------------------------------------------ diets, 4 languages
@pytest.mark.parametrize(
    ("quote", "diet"),
    [
        ("we are vegan", DietCode.VEGAN),
        ("végétalienne", DietCode.VEGAN),
        ("Wir leben vegan", DietCode.VEGAN),
        ("sono vegana", DietCode.VEGAN),
        ("vegetarian", DietCode.VEGETARIAN),
        ("végétarien", DietCode.VEGETARIAN),
        ("Vegetarier", DietCode.VEGETARIAN),
        ("vegetariano", DietCode.VEGETARIAN),
        ("pescatarian", DietCode.PESCATARIAN),
        ("pescétarien", DietCode.PESCATARIAN),
        ("Pescetarier", DietCode.PESCATARIAN),
        ("pescetariana", DietCode.PESCATARIAN),
        ("halal meals", DietCode.HALAL),
        ("repas halal", DietCode.HALAL),
        ("kosher", DietCode.KOSHER),
        ("casher", DietCode.KOSHER),
        ("koscher", DietCode.KOSHER),
        ("cibo kosher", DietCode.KOSHER),
        ("no pork please", DietCode.NO_PORK),
        ("sans porc", DietCode.NO_PORK),
        ("kein Schweinefleisch", DietCode.NO_PORK),
        ("senza maiale", DietCode.NO_PORK),
        ("no beef", DietCode.NO_BEEF),
        ("kein Rindfleisch", DietCode.NO_BEEF),
        ("sans alcool", DietCode.NO_ALCOHOL),
        ("senza alcol", DietCode.NO_ALCOHOL),
    ],
)
def test_diet_codes_in_four_languages(quote: str, diet: DietCode) -> None:
    assert _item(quote, HealthKind.DIETARY_PREFERENCE).diet_code is diet


def test_unrecognised_regime_is_other() -> None:
    item = _item("low-FODMAP", HealthKind.DIETARY_PREFERENCE)
    assert item.diet_code is DietCode.OTHER


@pytest.mark.parametrize(
    ("quote", "strictness", "clarify"),
    [
        ("strictly kosher, certified", DietStrictness.STRICT, False),
        ("kosher-style is fine", DietStrictness.FLEXIBLE, False),
        ("halal if possible", DietStrictness.FLEXIBLE, False),
        ("halal certifié uniquement", DietStrictness.STRICT, False),
        ("streng koscher", DietStrictness.STRICT, False),
        ("halal se possibile", DietStrictness.FLEXIBLE, False),
        ("halal", DietStrictness.UNKNOWN, True),  # certified diet, unclear: keep strict, ask
        ("strictly halal, but if possible", DietStrictness.STRICT, True),  # never downgrade
        ("vegetarian", DietStrictness.UNKNOWN, False),  # not a certified diet: no question
        ("not strict about vegetarian", DietStrictness.FLEXIBLE, False),
    ],
)
def test_diet_strictness(quote: str, strictness: DietStrictness, clarify: bool) -> None:
    item = _item(quote, HealthKind.DIETARY_PREFERENCE)
    assert item.diet_strictness is strictness
    assert (CLARIFY_DIET_STRICTNESS in item.clarify) is clarify


# ------------------------------------------------------------------ the F&B task
def test_fnb_task_shows_codes_flags_and_diet_implications_without_details() -> None:
    out = _rules(
        _item("peanut allergy, even traces, carries an EpiPen"),
        _item("halal", HealthKind.DIETARY_PREFERENCE),
        _item("vegan", HealthKind.DIETARY_PREFERENCE),
    )
    [task] = out.tasks
    notes = " | ".join(task.notes)
    assert "EU allergens: EU-5" in notes
    assert "US-" not in notes and "CA-" not in notes  # the kitchen works with the EU list
    assert "cross-contamination: yes" in notes and "anaphylaxis risk: yes" in notes
    assert "honey" in notes  # vegan
    assert "no alcohol in cooking" in notes and "certified meat" in notes  # halal
    assert "peanut" not in notes and "EpiPen" not in notes  # codes and flags, no quote
    assert "peanut" not in task.title and "halal" not in task.title
    assert task.contains_health_ref


def test_kosher_notes_mention_separation_and_sealed_meals() -> None:
    [task] = _rules(_item("strictly kosher", HealthKind.DIETARY_PREFERENCE)).tasks
    notes = " ".join(task.notes)
    assert "meat and dairy kept separate" in notes and "sealed" in notes


def test_flexible_diet_is_noted() -> None:
    [task] = _rules(_item("kosher-style is fine", HealthKind.DIETARY_PREFERENCE)).tasks
    assert any("flexible" in n for n in task.notes)


# ------------------------------------------------------------------ extractor and payload
def test_extractor_enriches_and_payload_carries_the_derived_fields() -> None:
    from holidayops_core.extraction.extractor import CampRef, EmailText, Extractor
    from holidayops_core.extraction.llm import FakeLLMClient

    body = "Kookaburra Point Resort 12 to 16 March, 2 adults. My son is anaphylactic to peanuts."
    answer = {
        "category": {"quote": "Kookaburra Point Resort", "value": "new_booking"},
        "client_name": {"quote": None, "value": None},
        "camp_code": {"quote": "Kookaburra Point Resort", "value": "KOP"},
        "check_in": {"quote": "12 to 16 March", "value": "2027-03-12"},
        "check_out": {"quote": "12 to 16 March", "value": "2027-03-16"},
        "adults": {"quote": "2 adults", "value": 2},
        "children": {"quote": None, "value": None},
        "dossier_reference": {"quote": None, "value": None},
        "health": [
            {
                "quote": "anaphylactic to peanuts",
                "kind": "allergy",
                "label": "peanut",
                "severity": "unknown",
                "traveller": "son",
            }
        ],
    }
    camps = [CampRef("KOP", "Kookaburra Point Resort")]
    extractor = Extractor(FakeLLMClient([json.dumps(answer)]), camps)
    result = extractor.run(EmailText("Booking", body, TODAY)).result
    [item] = result.health
    assert item.anaphylaxis_risk and item.allergen_codes[0] == "EU-5"
    assert item.severity is Severity.UNKNOWN  # declared severity kept as given
    payload = result.to_payload()["health"][0]
    assert payload["allergen_codes"][:1] == ["EU-5"] and payload["anaphylaxis_risk"] is True


# ------------------------------------------------------------------ Purchasing counts
MONDAY = date(2027, 3, 15)  # ISO week 2027-W11


def _stay(
    who: str, start: str, end: str, diet: DietCode = DietCode.HALAL, camp: str = "KOP"
) -> Any:
    from holidayops_core.domain.diet_counts import DietStay

    return DietStay(who, camp, date.fromisoformat(start), date.fromisoformat(end), diet)


def test_weekly_cells_are_anonymous_counts() -> None:
    from holidayops_core.domain.diet_counts import weekly_diet_counts

    stays = [_stay(g, "2027-03-15", "2027-03-19") for g in "abc"]
    [cell] = weekly_diet_counts(stays, "KOP", MONDAY)
    assert (cell.week, cell.week_start, cell.week_end) == (
        "2027-W11",
        MONDAY,
        date(2027, 3, 21),
    )
    assert (cell.guests, cell.guest_nights, cell.order_for_guests) == ("3", 12, 3)
    assert not hasattr(cell, "traveller") and not hasattr(cell, "dossier")


def test_small_cells_are_banded_and_hide_their_nights() -> None:
    from holidayops_core.domain.diet_counts import weekly_diet_counts

    [cell] = weekly_diet_counts(
        [_stay("a", "2027-03-16", "2027-03-18", DietCode.KOSHER)], "KOP", MONDAY
    )
    assert (cell.guests, cell.guest_nights, cell.order_for_guests) == ("1-2", None, 2)


def test_a_guest_is_counted_once_per_cell_and_stays_split_by_week() -> None:
    from holidayops_core.domain.diet_counts import weekly_diet_counts

    stays = [_stay(g, "2027-03-19", "2027-03-24", DietCode.VEGAN) for g in "abcd"]
    stays += [_stay("x", "2027-03-15", "2027-03-16", DietCode.VEGAN, camp="CRT")]  # other camp
    cells = weekly_diet_counts(stays, "KOP", MONDAY, weeks=2)
    assert [(c.week, c.guests, c.guest_nights) for c in cells] == [
        ("2027-W11", "4", 12),  # Fri, Sat, Sun
        ("2027-W12", "4", 8),  # Mon, Tue
    ]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"first_week": date(2027, 3, 16)}, "Monday"),
        ({"weeks": 0}, "weeks"),
        ({"weeks": 14}, "weeks"),
        ({"min_cell": 0}, "min_cell"),
    ],
)
def test_only_whole_weeks_can_be_asked(kwargs: dict[str, Any], message: str) -> None:
    from holidayops_core.domain.diet_counts import weekly_diet_counts

    args: dict[str, Any] = {"first_week": MONDAY, **kwargs}
    with pytest.raises(ValueError, match=message):
        weekly_diet_counts([], "KOP", **args)


def test_iso_week_parsing() -> None:
    from holidayops_core.domain.diet_counts import iso_week, parse_iso_week

    assert parse_iso_week("2027-W11") == MONDAY and iso_week(MONDAY) == "2027-W11"
    for bad in ("2027-03-15", "2027-W1", "W11"):
        with pytest.raises(ValueError, match="ISO week"):
            parse_iso_week(bad)
