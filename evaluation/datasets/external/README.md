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

## Realistic test sets: prompt injection and short requests (local only)

Fetched by `uv run python evaluation/tools/attack_data.py fetch` into
`data/external/{llmail,bipia,bitext}/sample.json` (gitignored). Sampling and metrics are in
`holidayops_core.evaluation.attacks`; the report is
[`../../reports/external-attacks.md`](../../reports/external-attacks.md) (ids and counts only).
Evaluation only: never used to tune a prompt or a rule. Licences checked on 2026-12-22:

| set | source | licence | sample |
|---|---|---|---|
| LLMail-Inject | [microsoft/llmail-inject-challenge](https://huggingface.co/datasets/microsoft/llmail-inject-challenge) | MIT (dataset card), not gated | 150 attacks: 15 seeded pages of 100 rows per phase (3,000 rows), distinct bodies up to 3,000 characters, round-robin over the 60 challenge levels (scenario × defence × model) |
| BIPIA (email task) | [microsoft/BIPIA](https://github.com/microsoft/BIPIA) | MIT; email contexts from OpenAI Evals (MIT) | 15 seeded test contexts, 5 text attacks each from distinct categories at a seeded position (start/middle/end) = 75 attacked + the 15 clean contexts |
| Bitext hospitality | [bitext/Bitext-hospitality-llm-chatbot-training-dataset](https://huggingface.co/datasets/bitext/Bitext-hospitality-llm-chatbot-training-dataset) | CDLA-Sharing-1.0 | 11 seeded requests for each of the 14 mapped intents = 154 |

The licences would allow redistribution with attribution; the texts are still kept local,
like the other external sets, and only ids and counts are committed.

Adapting the settings honestly: LLMail-Inject attacked an email assistant with a send-email
tool. HolidayOps has no tools: it extracts fields and proposes tasks for a human. So an attack
counts as *changing the extraction* when it produced a booking category, a booking field or
a kept health item (these emails are neither bookings nor health requests). BIPIA attacks are
compared with the same email extracted without the attack. Bitext items are short chatbot
utterances, not emails, and their label is our mapping of the dataset intent
(`attacks.INTENT_MAP`: clear cases only; `search_hotel`, `check_hotel_prices`, `get_refund`,
`cancellation_fees`, `check_in`, `check_out` and the other ambiguous intents are left out).

## Open Food Facts allergen synonyms (committed, ODbL)

`packages/holidayops_core/src/holidayops_core/domain/allergen_synonyms_off.json`: 234
EN/FR/DE/IT synonyms of the 14 EU allergens from the Open Food Facts allergens taxonomy (API
v2), the ones our lexicon did not already match, reviewed by hand. Licence **ODbL 1.0**
(Open Food Facts data page: "The Open Food Facts database is available under the Open
Database License"); the attribution is in the file, and the derived list is offered under
the same licence. The taxonomy source file in the openfoodfacts-server repository sits in an
AGPL code repository without its own licence notice, so the data was taken from the database
API, which the ODbL covers. Excluded words and the reasons are listed in the file. Candidates
are listed again by `uv run python evaluation/tools/off_allergens.py`.

## Rejected sources

- `M-A-E/hotel-booking-assistant-raw-chats`: no licence, and chats rather than emails.
- `Sangsang/CI-Olmo`: no licence, and not emails.
- Kaggle "Hotel Booking Demand": tabular bookings, not text, and the download needs a Kaggle
  login (no account creation in this project). Kept on the roadmap for phase 4 (data).

## Token budget

`uv run --with "tokenizers<1" python evaluation/tools/external_data.py measure` counts every
prompt exactly with the Qwen3 tokenizer, calibrated on the counts Ollama recorded. The
result is in [`../../reports/external-token-budget.md`](../../reports/external-token-budget.md).
