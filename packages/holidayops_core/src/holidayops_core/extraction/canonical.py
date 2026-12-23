"""The canonical email text: the one string every quote offset refers to (ADR 026).

The model reads it, the alignment step measures offsets in it, the API stores it as
``body_text``, and the Requests screen highlights quotes in it. Every path builds it here:

- extraction (``Extractor.run``, cassette keys, evaluation gold sources);
- ingestion (``request_email``: the ``email`` part of a ``POST /v1/requests`` body, used by
  the demo loader and by the mail worker when it is wired);
- the screen (``CANONICAL_TEXT_VERSION`` travels in the extraction payload as
  ``text_version``; the screen highlights only texts built by the version it knows).

Changing the format changes every offset and every cassette key (the user prompt holds it):
bump ``CANONICAL_TEXT_VERSION`` and re-record, never edit it in place.
"""

from datetime import datetime
from typing import Any

from holidayops_core.extraction.alignment import nfc

CANONICAL_TEXT_VERSION = "1"


def canonical_email_text(subject: str, body: str) -> str:
    """``"Subject: <subject>"``, a blank line, then the body; NFC-normalised."""
    return nfc(f"Subject: {subject}\n\n{body}")


def request_email(
    *,
    message_id: str,
    from_address: str,
    subject: str,
    body: str,
    language: str | None,
    received_at: datetime,
) -> dict[str, Any]:
    """The ``email`` object of a ``POST /v1/requests`` body, with the canonical text."""
    return {
        "message_id": message_id,
        "from_address": from_address,
        "subject": subject,
        "body_text": canonical_email_text(subject, body),
        "language": language,
        "received_at": received_at.isoformat(),
    }
