# ADR 026: One canonical email text for every quote offset

**Status:** Accepted (phase 2, owner decision of 23 December 2026)

## Context

Every extracted field and health item carries an exact quote and its offsets (`start`,
`end`). The model reads the email as `"Subject: <subject>"`, a blank line, then the body, and
the alignment step measures offsets in that text. Until now the format lived in
`compose_source()` inside the extractor; the demo loader happened to store the same text as
`body_text`, and the Requests screen highlighted quotes in whatever `body_text` held. Nothing
tied the paths together: a mail worker storing only the body would shift every highlight by
the length of the subject line, silently, and the reviewer would see the wrong words marked.

## Decision

One versioned function builds the text, and every path uses it:

| Path | Where |
|---|---|
| Extraction (the text the model reads and offsets are measured in) | `Extractor.run` → `canonical_email_text` |
| Evaluation (gold source, cassette keys) | `GoldEmail.source`, `bench.email_text` → `Extractor` |
| Ingestion (`email.body_text` of `POST /v1/requests`) | `request_email()`: the demo loader now, the mail worker when wired |
| Screen highlighting | the payload's `text_version` must equal `CANONICAL_TEXT_VERSION` |

- `holidayops_core.extraction.canonical.canonical_email_text(subject, body)` returns
  `nfc("Subject: {subject}\n\n{body}")`. `compose_source` remains as an alias.
- `CANONICAL_TEXT_VERSION = "1"`. The extraction payload carries it as `text_version`.
  The screen highlights quotes only when the payload's version is the one it knows (payloads
  without the key predate it and are version 1). Otherwise it shows the plain text and says
  why, rather than marking the wrong words.
- The format is never edited in place: a change is a new version, new cassettes and a
  re-benchmark, because it moves every offset and every recorded prompt.
- No database change: `ops.inbound_email.body_text` already holds the canonical text.

## Tests

- `tests/unit/test_canonical_text.py`: the format and NFC; extractor, evaluation gold, demo
  bodies and `request_email` produce the same text; every dev gold quote is found in it;
  the payload names its version.
- `services/backoffice/backoffice_tests/test_canonical_text_path.py`: the 8 demo bodies are
  POSTed with a worker key, read back from the database (byte-identical), and rendered by the
  Requests screen. The rendered email equals the stored text character for character, and
  every exactly quoted field and health item is highlighted at its offsets. A payload with
  another `text_version` is shown without highlights.

## Consequences

- The mail worker must build its body with `request_email()`, and its own test must assert
  `body_text == canonical_email_text(subject, body)`: the version key cannot detect a worker
  that stores the raw body under the current version.
- Fuzzy-matched quotes point at the matched span, which can differ from the quote by a few
  characters: they are highlighted at their offsets but not compared character for character.
