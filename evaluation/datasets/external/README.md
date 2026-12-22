# External evaluation sets

Evaluation only: never used for prompt work or rule tuning, and reported separately from
the synthetic splits.

## `tasksource_negatives.json` (local only for now, gitignored)

- Source: [tasksource/synthetic-typed-decisions](https://huggingface.co/datasets/tasksource/synthetic-typed-decisions),
  licence **Apache-2.0** (dataset card). Synthetic emails; each item keeps its dataset id
  (`source_id`) for attribution.
- Selection: 60 emails, fixed seed 42. Domain tiers in order: hospitality first, then
  travel, then general customer service. Emails with a booking intent or a health, dietary or
  accessibility mention are screened out by regexes in `holidayops_core.evaluation.external`.
  All 60 were then read by hand (see the `review` field).
- Gold by construction: category not in {new_booking, modification, cancellation}; booking
  fields null; no health items. Metrics: false booking rate, false booking fields, false
  health items before and after the health filter.
- **Not committed.** The repository is public and the owner has not reviewed the 60 emails
  yet, so the file is gitignored and has never been in a commit. Its content can still be
  redistributed under Apache-2.0 with attribution, so it may be committed after that review.
- Rebuild, byte for byte (fixed seed, stable order):
  `uv run --with pyarrow python evaluation/tools/external_data.py fetch`.
  The expected SHA-256 is
  `eb2a809c9dffde68592ac94b73b30e868431a5bdb4203762cd13fc7888fdf9b1`.
- Without the file, the scoring CLI and the token measurement skip this set with a
  message. No test needs it.

## Enron noise set (local only, never committed)

- 50 emails from the Hugging Face mirror
  [snoop2head/enron_aeslc_emails](https://huggingface.co/datasets/snoop2head/enron_aeslc_emails)
  (Date/From/To/Subject/Body layout; the mirror card has no licence tag). Fetched at seeded
  row offsets through the datasets-server rows API, not downloaded whole (about 1 GB).
- Stored in `data/external/enron/` (gitignored). Only aggregate metrics are committed.

## Rejected sources

- `M-A-E/hotel-booking-assistant-raw-chats`: no licence, and chats rather than emails.
- `Sangsang/CI-Olmo`: no licence, and not emails.
- Kaggle "Hotel Booking Demand": tabular bookings, not text. Kept for phase 4 (data).

## Token budget

`uv run --with "tokenizers<1" python evaluation/tools/external_data.py measure` counts every
prompt exactly with the Qwen3 tokenizer, calibrated on the counts Ollama recorded. The
result is in [`../../reports/external-token-budget.md`](../../reports/external-token-budget.md).
