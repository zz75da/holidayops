# LLM benchmark: email extraction

Prompt version `2026-12-22.6`. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native. Ollama, Q4_K_M weights, temperature 0, thinking disabled, `num_ctx` 2048, one email at a time, one model in memory at a time (unloaded before the next). Latency is end to end per email, re-ask included; the model is loaded before timing starts.

## Selection rule (fixed before running)

1. Disqualify models whose extraction fails on more than 5 % of emails.
2. Keep models within 5 points of the best **health recall** (a missed allergy is the costliest error).
3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.

**Winner: `qwen3:1.7b`**

## Dev split (10 generated emails)

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Quote before value (fields) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3:1.7b` | 83.8 % | 100.0 % | 100.0 % | 0 | 0.0 % | 7 (0) | 100.0 % | 0.0 % | 0.0 % | 4.6 s / 7.9 s | 1.47 / 1.47 GB (100.0 % on GPU) | 2.62 GB / 37 % |

### Accuracy per field (dev)

| Field | `qwen3:1.7b` |
|---|---|
| category | 70.0 % |
| client_name | 100.0 % |
| camp_code | 80.0 % |
| check_in | 100.0 % |
| check_out | 90.0 % |
| adults | 80.0 % |
| children | 80.0 % |
| dossier_reference | 70.0 % |
| *all fields, en* | 83.8 % |

Emails with a high-impact value waiting for confirmation (dev): `qwen3:1.7b` 1 of 10 (10%)

Unrecognised dossier references, R022 (dev): `qwen3:1.7b` 3

Enrichment (dev, `qwen3:1.7b`): allergen codes on 3 of 3 allergy, intolerance or condition items; a specific diet code on 1 of 1 diet items; 0 class upgrades (R020); 0 items to clarify with the guest (R021).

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
