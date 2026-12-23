# LLM benchmark: email extraction

Prompt version `2026-12-22.5`. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native. Ollama, Q4_K_M weights, temperature 0, thinking disabled, `num_ctx` 4096, one email at a time, one model in memory at a time (unloaded before the next). Latency is end to end per email, re-ask included; the model is loaded before timing starts.

## Selection rule (fixed before running)

1. Disqualify models whose extraction fails on more than 5 % of emails.
2. Keep models within 5 points of the best **health recall** (a missed allergy is the costliest error).
3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.

**Winner: `qwen3:4b-instruct-2507-q4_K_M`**

## Dev split (52 generated emails)

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Quote before value (fields) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 96.9 % | 95.2 % | 100.0 % | 2 | 5.3 % | 36 (0) | 100.0 % | 0.0 % | 0.0 % | 22.2 s / 36.5 s | n/a | n/a (replayed) |

### Accuracy per field (dev)

| Field | `qwen3:4b-instruct-2507-q4_K_M` |
|---|---|
| category | 92.3 % |
| client_name | 98.1 % |
| camp_code | 96.2 % |
| check_in | 98.1 % |
| check_out | 96.2 % |
| adults | 96.2 % |
| children | 100.0 % |
| dossier_reference | 98.1 % |
| *all fields, de* | 97.5 % |
| *all fields, en* | 95.0 % |
| *all fields, fr* | 97.5 % |
| *all fields, it* | 98.2 % |

## How to read

- Field accuracy counts a correct null (the email does not state the field) as correct.
- Health recall: a gold item counts as found when an extracted item is grounded on an overlapping span of the email (kind and label are checked by the human reviewer).
- Health FP items: extracted health items overlapping no gold item. FP emails: share of emails without any health information where something was extracted.
- Set aside by filter (real): health items the deterministic post-filter set aside (quote not in the email, placeholder, "no allergies"); in brackets, those that overlapped a real item, i.e. recall the filter cost. They stay visible to the reviewer.
- Quote before value (fields): share of answers where all 8 fields had the quote before the value (evidence generated first, ADR 008). Health items are not counted: Ollama writes their keys in alphabetical order (kind, label, quote, ...).
- VRAM: read after the first email (model loaded with the requests' num_ctx).
- Invalid JSON: the first answer failed schema validation and was re-asked once.
- Numbers are specific to this synthetic data set and this GPU.
