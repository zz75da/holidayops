"""One canonical email text for extraction, evaluation, ingestion and the screen (ADR 026)."""

import unicodedata
from datetime import UTC, date, datetime

from holidayops_core.evaluation import bench
from holidayops_core.evaluation.demo import DEMO_EMAILS, _gold, demo_request_bodies
from holidayops_core.extraction.canonical import (
    CANONICAL_TEXT_VERSION,
    canonical_email_text,
    request_email,
)
from holidayops_core.extraction.extractor import EmailText, Extractor, compose_source
from holidayops_core.extraction.llm import FakeLLMClient
from holidayops_core.extraction.payload import request_payload
from holidayops_core.extraction.schema import ExtractionResult
from holidayops_core.rules.engine import RulesOutcome
from holidayops_core.synthetic import fixtures


def test_format_is_subject_line_blank_line_body() -> None:
    assert canonical_email_text("Hi", "Body\nline") == "Subject: Hi\n\nBody\nline"


def test_text_is_nfc_so_offsets_count_composed_characters() -> None:
    decomposed = unicodedata.normalize("NFD", "Café")
    text = canonical_email_text(decomposed, decomposed)
    assert text == "Subject: Café\n\nCafé"
    assert unicodedata.is_normalized("NFC", text)


def test_legacy_name_is_the_same_function() -> None:
    assert compose_source("a", "b") == canonical_email_text("a", "b")


def test_request_email_stores_the_canonical_text() -> None:
    received = datetime(2027, 1, 2, 9, 0, tzinfo=UTC)
    email = request_email(
        message_id="<m@ex.org>",
        from_address="g@ex.org",
        subject="Booking",
        body="Two adults",
        language="en",
        received_at=received,
    )
    assert email["body_text"] == canonical_email_text("Booking", "Two adults")
    assert email["subject"] == "Booking"
    assert email["received_at"] == "2027-01-02T09:00:00+00:00"


def test_payload_names_the_text_version_its_offsets_refer_to() -> None:
    result = ExtractionResult(model="m", prompt_version="p")
    payload = request_payload(result, RulesOutcome())
    assert payload["text_version"] == CANONICAL_TEXT_VERSION


def _echo() -> FakeLLMClient:
    return FakeLLMClient(lambda _request: "{}")


def test_extractor_and_evaluation_see_the_canonical_text() -> None:
    # Evaluation path: gold email -> EmailText -> Extractor; the gold source is the same text.
    for gold in fixtures.generated_split("dev")[:20]:
        text = canonical_email_text(gold.subject, gold.body)
        assert gold.source == text
        outcome = Extractor(_echo(), bench.CAMP_REFS).run(bench.email_text(gold))
        assert outcome.source == text


def test_gold_quotes_are_found_in_the_canonical_text_on_dev() -> None:
    missing = [
        (g.id, name)
        for g in fixtures.generated_split("dev")
        for name, f in g.fields.items()
        if f.get("quote") and f["quote"] not in g.source
    ]
    assert missing == []


def test_demo_bodies_store_the_canonical_text_of_their_gold_email() -> None:
    bodies = demo_request_bodies()
    for demo, body in zip(DEMO_EMAILS, bodies, strict=True):
        gold = _gold(demo)
        assert body["email"]["body_text"] == canonical_email_text(gold.subject, gold.body)
        assert body["extraction"]["text_version"] == CANONICAL_TEXT_VERSION


def test_extractor_text_matches_request_email_text() -> None:
    email = EmailText("Hello", "We are 2 adults", date(2027, 1, 1), "en")
    outcome = Extractor(_echo(), bench.CAMP_REFS).run(email)
    stored = request_email(
        message_id="<m@ex.org>",
        from_address="g@ex.org",
        subject=email.subject,
        body=email.body,
        language=email.language,
        received_at=datetime(2027, 1, 1, tzinfo=UTC),
    )["body_text"]
    assert outcome.source == stored
