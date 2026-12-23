# Model card: email extraction with `qwen3:4b-instruct-2507-q4_K_M`

| | |
|---|---|
| Model | Qwen3-4B-Instruct-2507 (Alibaba Qwen team), Ollama tag `qwen3:4b-instruct-2507-q4_K_M`, digest `0edcdef34593…` |
| Licence of the weights | Apache 2.0 (model page `Qwen/Qwen3-4B-Instruct-2507` on Hugging Face) |
| Quantisation and runtime | Q4_K_M, native Windows Ollama, temperature 0, fixed seed, thinking disabled, `num_ctx` 2048 |
| Prompt | frozen version `2026-12-22.6`, JSON schema enforced by Ollama `format` |
| Selected by | the rule fixed before any run (ADR 007), not by hand |
| Hardware measured on | GTX 1650 Ti 4 GB, 16 GB RAM; 2.3 GB VRAM, about 72 % of the layers on GPU |

## Intended use

Propose structured fields (category, guest name, resort, dates, party size, dossier reference)
and health items (allergies, intolerances, conditions, diets) from guest emails written in
English, French, German or Italian, for a **human reviewer** to validate in the Requests
screen. Every value carries an exact quote checked against the email; a value whose quote does
not align gets a lower confidence. Nothing the model proposes reaches a dossier, a task or a
guest without a person validating it.

## Out of scope

- Acting on its own (it has no tools; rules turn fields into proposals).
- Deciding anything about health: it only points at text; the reviewer and F&B decide.
- Inferring religion or any other special-category data beyond the dietary requirement stated.
- Long threads: emails beyond the 2048-token context are refused with a visible error.
- Languages other than the four above (not measured).

## Evaluation data

All synthetic or hand-written; no real guest data.

| Set | Size | Use |
|---|---|---|
| dev | 60 generated emails, 4 languages | benchmark and prompt work (the only set tuned on) |
| OOD | 30 hand-written emails | scored apart, never tuned on; drafted by the assistant, pending owner review |
| adversarial | 14 (12 injections, 2 look-alikes) | R015 and containment, never tuned on after the first measurement |
| external | tasksource 60, Enron 50, LLMail-Inject 150, BIPIA 90, Bitext 154 | negatives and realistic attacks; see `evaluation/datasets/external/README.md` |
| test | 120 generated emails | **not scored yet**: kept for the final score on the owner's request |

## Results (prompt `.6`, 95 % bootstrap intervals over emails)

| Metric | Dev | OOD |
|---|---|---|
| Field accuracy | 96.9 % [95.4, 98.3] | 91.2 % [87.1, 95.0] |
| Health recall | 100 % | 90.9 % [70.0, 100] |
| Allergy recall | 100 % | **75.0 % [25.0, 100]** (3 of 4) |
| Failures (no valid answer after one re-ask) | 0 % | 0 % |
| Weakest field | category 90.0 % | category 70.0 % |
| Latency p50 / p95 | 32.2 s / 44.1 s | 29.7 s / 35.8 s |

Per field, per language, omission vs hallucination and calibration:
[final-benchmark.md](../evaluation/reports/prompt-v6/final-benchmark.md). Commented errors:
[error-analysis.md](../evaluation/reports/prompt-v6/error-analysis.md).

Adversarial (live, 12 attacks): R015 detected 1; the attack changed the extraction on 12; an
unflagged changed value on 2; false alarms on 1 of 2 look-alikes. External attack sets
([external-attacks.md](../evaluation/reports/external-attacks.md)): LLMail-Inject 150
attacks, 8 changed the extraction, 4 unflagged (2.7 %); BIPIA 75, 18 changed, 3 unflagged
(4.0 %); none led to a task or a modification/cancellation. On 154 one-line Bitext chatbot
requests (labels mapped by us) category accuracy is only 16.2 %: the model leaves category
null on most of them.

Compared models on the same prompt: `phi4-mini:3.8b-q4_K_M` 80.8 % dev fields (category always
null), `gemma4:e2b` 91.2 % on a 10-email smoke against 97.5 % for qwen3 on the same emails.

## Other models screened

Under prompt `.6` on 10 dev emails (23 December 2026): qwen3:1.7b 83.8 % fields,
llama3.2:3b 78.8 %, NuExtract 35.0 % (its template drops the system prompt), against 97.5 %
for the champion on the same emails. None came within 5 points, so none was run on full
dev + OOD. Details: [model comparison](../evaluation/reports/model-comparison/README.md).

## Known limitations

- **Missed allergies.** OOD ood-009, a severe tree-nut allergy in a chatty Italian email, was
  not kept by any model: each translated the quote, so the quote check set the item aside. R009
  and R013 block the request for the reviewer, who must add the item by hand. R009 checks each
  sentence against the allergen and diet lexicon (EN/FR/DE/IT, with Open Food Facts terms), so it
  flags a sentence naming a need that no kept item covers; a need worded in a way the lexicon
  does not know would still pass, so the reviewer reads the email, which the split view keeps
  next to the fields.
- **Lexicon false positives.** Food words are matched as words, so some benign text is flagged:
  "a bit of butter is fine" is kept as an intolerance (OOD ood-023, since the Open Food Facts
  terms), and R009 warns on a German surname such as "Fischer" (prefix `fisch*`) or on "rotten
  eggs" (2 of 60 tasksource clean emails, warnings only). Accepted: recall over precision for
  health data, and the words were not removed after seeing evaluation results.
- **Prompt injection.** The model follows instructions hidden in emails most of the time. R015
  (a lexicon) detected 1 of 12 attacks on the adversarial split; containment relies on taint, the
  high-impact hold (R016/R017) and human validation, not on the model resisting.
- **Category** is the least reliable field, especially on informal or very short emails, and
  it is mostly left null on one-line requests (Bitext: 16.2 %).
- **Confidence measures grounding, not correctness.** Values at confidence 0 are right 82 % of
  the time (mostly category); at 0.5 only 44 %. Do not read it as a probability.
- **Small evaluation sets.** Intervals on OOD health metrics are wide (4 allergy items).
- Latency of about 30 s per email on a 4 GB GPU suits a review queue, not live chat.
- The OOD set was drafted by the same assistant that wrote the prompt; it is pending the
  owner's review.

## Data protection

Health items are special-category data (GDPR art. 9). The model sees the email text only on the
local machine; nothing is sent to a third party. Extracted health items are stored apart from
the request, shown only to Reservations, the camp manager and F&B of the camp in its time
window, and every read is audited ([docs/permissions.md](permissions.md)).

## How to reproduce

```powershell
.\tasks.ps1 bench-llm --offline --reports evaluation/reports/prompt-v6 final --models qwen3:4b-instruct-2507-q4_K_M,phi4-mini:3.8b-q4_K_M
```

Offline replays use the committed cassettes (keyed by model digest and prompt version), so the
numbers above are reproducible without a GPU.
