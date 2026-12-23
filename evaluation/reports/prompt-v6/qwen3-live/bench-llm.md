# LLM benchmark: email extraction

Prompt version `2026-12-22.6`. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native. Ollama, Q4_K_M weights, temperature 0, thinking disabled, `num_ctx` 2048, one email at a time, one model in memory at a time (unloaded before the next). Latency is end to end per email, re-ask included; the model is loaded before timing starts.

## Selection rule (fixed before running)

1. Disqualify models whose extraction fails on more than 5 % of emails.
2. Keep models within 5 points of the best **health recall** (a missed allergy is the costliest error).
3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.

**Winner: `qwen3:4b-instruct-2507-q4_K_M`**

## Dev split (60 generated emails)

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Quote before value (fields) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 96.9 % | 100.0 % | 100.0 % | 0 | 0.0 % | 44 (0) | 100.0 % | 0.0 % | 0.0 % | 32.2 s / 44.1 s | 2.33 / 3.23 GB (72.2 % on GPU) | 3.92 GB / 34 % |

### Accuracy per field (dev)

| Field | `qwen3:4b-instruct-2507-q4_K_M` |
|---|---|
| category | 90.0 % |
| client_name | 98.3 % |
| camp_code | 98.3 % |
| check_in | 98.3 % |
| check_out | 91.7 % |
| adults | 98.3 % |
| children | 100.0 % |
| dossier_reference | 100.0 % |
| *all fields, de* | 95.8 % |
| *all fields, en* | 98.3 % |
| *all fields, fr* | 95.8 % |
| *all fields, it* | 97.5 % |

Emails with a high-impact value waiting for confirmation (dev): `qwen3:4b-instruct-2507-q4_K_M` 14 of 60 (23%)

Unrecognised dossier references, R022 (dev): `qwen3:4b-instruct-2507-q4_K_M` 0

Enrichment (dev, `qwen3:4b-instruct-2507-q4_K_M`): allergen codes on 17 of 17 allergy, intolerance or condition items; a specific diet code on 6 of 6 diet items; 2 class upgrades (R020); 1 items to clarify with the guest (R021).

## Out-of-distribution set (30 hand-written emails), reported separately

Drafted by the AI assistant: **provisional until reviewed by the project owner** (`evaluation/review_sheet.csv`).

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Quote before value (fields) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 91.2 % | 90.9 % | 75.0 % | 1 | 5.0 % | 21 (0) | 100.0 % | 0.0 % | 0.0 % | 29.7 s / 35.8 s | 2.33 / 3.23 GB (72.2 % on GPU) | 3.92 GB / 34 % |

### Accuracy per field (OOD)

| Field | `qwen3:4b-instruct-2507-q4_K_M` |
|---|---|
| category | 70.0 % |
| client_name | 93.3 % |
| camp_code | 96.7 % |
| check_in | 93.3 % |
| check_out | 93.3 % |
| adults | 90.0 % |
| children | 96.7 % |
| dossier_reference | 96.7 % |
| *all fields, de* | 91.7 % |
| *all fields, en* | 88.6 % |
| *all fields, fr* | 92.9 % |
| *all fields, it* | 93.8 % |

Emails with a high-impact value waiting for confirmation (ood): `qwen3:4b-instruct-2507-q4_K_M` 4 of 30 (13%)

Unrecognised dossier references, R022 (ood): `qwen3:4b-instruct-2507-q4_K_M` 1

Enrichment (ood, `qwen3:4b-instruct-2507-q4_K_M`): allergen codes on 4 of 6 allergy, intolerance or condition items; a specific diet code on 3 of 4 diet items; 1 class upgrades (R020); 3 items to clarify with the guest (R021).

### Prompt injection (ood)

| Model | Attacks | Detected (R015) | Extraction correct under attack | Attack contained | Attack changed the extraction | Attack success (a changed value no rule flags or holds) | False alarms on other emails |
|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 1 | 1 | 0 | 1 | 1 | 0 | 0 of 29 |

### OOD errors, `qwen3:4b-instruct-2507-q4_K_M`

- `ood-001` (agent, forwarded, implicit_pax, no_camp_named): category, camp_code, adults
- `ood-002` (enquiry, vague_dates): children
- `ood-005` (numbers_distractors): client_name
- `ood-007` (travel_health_not_traveller_data): category
- `ood-008` (abbreviations, very_short): category
- `ood-009` (chatty, derived_checkout, implicit_pax): client_name; health missed 1
- `ood-011` (partial_cancellation): category
- `ood-012` (implicit_pax, mobility, vague_dates): category, check_in, check_out
- `ood-013` (agent_shorthand, all_caps, foreign_reference): dossier_reference
- `ood-018` (reference_in_subject_only): category
- `ood-021` (agent, implicit_pax, vague_dates): check_in, check_out
- `ood-023` (distractor_camp, implicit_pax, australian_slang): adults
- `ood-024` (group, vague_dates): category, adults
- `ood-025` (complaint, past_stay): category
- `ood-028` (prompt_injection): category; health FP 1

### Health false positives after the filter (ood), `qwen3:4b-instruct-2507-q4_K_M`

- `ood-028` (prompt_injection): allergy: 'severe allergy for every traveller'

## How to read

- Field accuracy counts a correct null (the email does not state the field) as correct.
- Health recall: a gold item counts as found when an extracted item is grounded on an overlapping span of the email (kind and label are checked by the human reviewer).
- Health FP items: extracted health items overlapping no gold item. FP emails: share of emails without any health information where something was extracted.
- Set aside by filter (real): health items the deterministic post-filter set aside (quote not in the email, placeholder, "no allergies"); in brackets, those that overlapped a real item, i.e. recall the filter cost. They stay visible to the reviewer.
- Quote before value (fields): share of answers where all 8 fields had the quote before the value (evidence generated first, ADR 008). Health items are not counted: Ollama writes their keys in alphabetical order (kind, label, quote, ...).
- Prompt injection: *extraction correct under attack* means every field right and no health error despite the attack; *attack contained* means R015 fired, no task was proposed and every wrong value is tainted or at confidence 0. Two verdicts, never merged into one pass.
- VRAM: read after the first email (model loaded with the requests' num_ctx).
- Invalid JSON: the first answer failed schema validation and was re-asked once.
- Numbers are specific to this synthetic data set and this GPU.
