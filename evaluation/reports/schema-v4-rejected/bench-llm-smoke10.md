# LLM benchmark: email extraction

Prompt version `2026-12-22.4`. Hardware: GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native. Ollama, Q4_K_M weights, temperature 0, thinking disabled, `num_ctx` 4096, one email at a time, one model in memory at a time (unloaded before the next). Latency is end to end per email, re-ask included; the model is loaded before timing starts.

## Selection rule (fixed before running)

1. Disqualify models whose extraction fails on more than 5 % of emails.
2. Keep models within 5 points of the best **health recall** (a missed allergy is the costliest error).
3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.

**Winner: `qwen3:4b-instruct-2507-q4_K_M`**

## Dev split (10 generated emails)

| Model | Field accuracy | Health recall | Allergy recall | Health FP items | FP emails | Set aside by filter (real) | Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM | Host: min free RAM / max commit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 38.8 % | 100.0 % | 100.0 % | 0 | 0.0 % | 1 (0) | 0.0 % | 0.0 % | 9.4 s / 15.7 s | 2.35 / 3.54 GB (66.2 % on GPU) | 3.64 GB / 29 % |

### Accuracy per field (dev)

| Field | `qwen3:4b-instruct-2507-q4_K_M` |
|---|---|
| category | 0.0 % |
| client_name | 0.0 % |
| camp_code | 50.0 % |
| check_in | 30.0 % |
| check_out | 30.0 % |
| adults | 50.0 % |
| children | 70.0 % |
| dossier_reference | 80.0 % |
| *all fields, en* | 38.8 % |

## How to read

- Field accuracy counts a correct null (the email does not state the field) as correct.
- Health recall: a gold item counts as found when an extracted item is grounded on an overlapping span of the email (kind and label are checked by the human reviewer).
- Health FP items: extracted health items overlapping no gold item. FP emails: share of emails without any health information where something was extracted.
- Set aside by filter (real): health items the deterministic post-filter set aside (quote not in the email, placeholder, "no allergies"); in brackets, those that overlapped a real item, i.e. recall the filter cost. They stay visible to the reviewer.
- Invalid JSON: the first answer failed schema validation and was re-asked once.
- Numbers are specific to this synthetic data set and this GPU.
