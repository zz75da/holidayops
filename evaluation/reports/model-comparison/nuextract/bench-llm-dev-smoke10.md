# LLM benchmark: email extraction

Prompt version `2026-12-22.6`. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native. Ollama, Q4_K_M weights, temperature 0, thinking disabled, `num_ctx` 2048, one email at a time, one model in memory at a time (unloaded before the next). Latency is end to end per email, re-ask included; the model is loaded before timing starts.

## Selection rule (fixed before running)

1. Disqualify models whose extraction fails on more than 5 % of emails.
2. Keep models within 5 points of the best **health recall** (a missed allergy is the costliest error).
3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.

**No model qualified.**

## Dev split (10 generated emails)

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Quote before value (fields) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `nuextract:latest` | 35.0 % | 0.0 % | 0.0 % | 1 | 14.3 % | 2 (0) | 100.0 % | 90.0 % | 70.0 % | 38.1 s / 40.8 s | 2.32 / 3.14 GB (73.9 % on GPU) | 2.21 GB / 38 % |

### Accuracy per field (dev)

| Field | `nuextract:latest` |
|---|---|
| category | 0.0 % |
| client_name | 20.0 % |
| camp_code | 40.0 % |
| check_in | 20.0 % |
| check_out | 20.0 % |
| adults | 40.0 % |
| children | 60.0 % |
| dossier_reference | 80.0 % |
| *all fields, en* | 35.0 % |

Emails with a high-impact value waiting for confirmation (dev): `nuextract:latest` 3 of 10 (30%)

Unrecognised dossier references, R022 (dev): `nuextract:latest` 0

Enrichment (dev, `nuextract:latest`): allergen codes on 0 of 1 allergy, intolerance or condition items; a specific diet code on 0 of 0 diet items; 0 class upgrades (R020); 0 items to clarify with the guest (R021).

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
