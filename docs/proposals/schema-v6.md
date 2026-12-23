# Proposal: extraction schema v6 (prompt `.7`)

Status: **Accepted, scheduled after v1.0** (owner, 23 December 2026). Accepted as a proposal
only; no work on prompt `.7` until the order below is done: v1.0 freeze → test split scored
once (only when the owner authorises it) → v6 / `.7` with a full re-benchmark.

Original status: proposed. Nothing here is implemented: prompt `.6`, its
schema (`LLMExtraction`), the cassettes and the gold fixtures stay frozen until the owner
agrees. Every change below alters the prompt fingerprint, so all of it would ship as **one**
new prompt version, followed by one re-benchmark.

## Why

| Evidence (prompt `.6`, qwen3) | Source |
|---|---|
| Category is left null on 125 of 154 one-line requests (Bitext); category accuracy 16.2 % | `evaluation/reports/external-attacks.md` |
| A null category was stored as `new_booking`, the column's default (`ops.request.category` is NOT NULL). The screen now asks the reviewer to choose (23 December), but the stored value stays a placeholder | `docs/autonomous-run-log.md`, 2026-12-23 |
| A date change can carry only one pair of dates: the model has to choose between the old and the new stay, and the gold has the same limit | error analysis, prompt v6 (suggestions) |
| `normalized_class` (allergy, intolerance, medical, preference) is derived by code from the quote, never asked of the model (ADR 021); the ablation was left for later | ADR 021, roadmap |
| Ollama's constrained decoding writes object keys in alphabetical order, so a health item's `kind`, `label` and `severity` are written **before** its `quote`, even though the schema lists the quote first | comments in `extraction/schema.py` and `evaluation/metrics.py` (the key-order check skips health items for this reason) |
| ood-009: the models translated the quote into English, so the item was set aside (`quote_not_found`) | error analysis, prompt v6 |

## Changes

### 1. Category is never null

- **Schema:** `category.value` becomes a required enum with one more value, `unknown` ("no
  request type stated"). `quote` may be null only for `unknown`; any other value needs its
  quote, as today.
- **Database:** an Alembic migration adds `unknown` to the `request_category` CHECK constraint
  (`native_enum=False`) and removes the `new_booking` default of `RequestCreate`. The ingestion
  stores the model's value as is.
- **Rules and screen:** `missing_category()` becomes `category == unknown`; the screen keeps
  the 23 December behaviour (prefilled when known, reviewer must choose otherwise). A new
  finding marks `unknown` as a warning, not a blocker.
- **Alternative rejected:** `other` as the catch-all. It would merge "a question that is no
  booking" with "the model could not tell", and the category metrics would hide the second one.

### 2. Old and new dates for modifications

- **Schema:** two optional quoted fields, `previous_check_in` and `previous_check_out`, used
  only when the guest names the stay being changed. `check_in` and `check_out` keep meaning
  the requested stay.
- **Rules:** R004 (check-out after check-in) on each pair; R016 (date change with no
  reference → inquiry) unchanged; a new finding when previous dates are given but don't match
  the dossier's dates (with a recognised reference).
- **Gold data:** every modification email in dev, validation, test, OOD and adversarial gains
  the two fields. This is a **relabelling** of frozen fixtures, so the owner reviews the new
  labels (the review sheet gets the two columns) before any measurement.
- **Risk:** more fields to fill means more chances for a wrong value on simple emails; measured
  separately (see the plan).

### 3. `normalized_class` asked of the model

- **Schema:** each health item gains `normalized_class` (allergy | intolerance | medical |
  preference), as in ADR 021.
- **Pipeline:** the deterministic class stays and is compared. When the two disagree, the
  **stricter** class is kept and `class_upgraded` is set, as today. The guest's words never
  weaken a need.
- **Measure:** agreement rate with the deterministic class on dev; cases where the model is
  stricter (possible lexicon gaps) are listed for review, not auto-added.

### 4. Evidence first in health items

- **Schema:** rename the LLM-side key `quote` to `evidence` in `LLMHealthItem` (mapped back to
  `quote` in `HealthItemResult`). Alphabetically, `evidence` comes before `kind`, `label`,
  `severity` and `traveller`, so the model writes the evidence first, as it already does for the
  fields (ADR 008).
- **Prompt:** one added line: "copy the guest's words in their language; never translate a
  quote". It targets the ood-009 failure.
- **Alternative rejected:** padding key names to force the order (`a_quote`): it works for the
  same reason but reads as a hack in a schema the reviewer may see.

## Re-benchmark plan

Fixed before any run, like the `.6` plan:

1. **One prompt version, `.7`,** with all four changes. The cassettes are keyed by prompt, so
   every `.6` cassette stays as the baseline and nothing is overwritten.
2. **Design on dev only.** The prompt wording and any rule change are tuned on dev (60 emails),
   never on validation, OOD, adversarial, the hold-out, the external sets or the test split.
3. **Runs (qwen3, the selected model):** dev → validation (once, a check) → OOD (once) →
   adversarial (once) → external negatives → attacks (Bitext matters most for category).
   About 4.5 h of model time at `.6` speeds; each run goes through `tasks.ps1 bench-llm` with
   the memory guard and `--reload-every 20`, Docker off. phi4-mini only if the owner asks.
4. **Acceptance, all required** (else `.6` stays):
   - dev field accuracy ≥ 95.9 % (`.6`: 96.9 %, minus 1 point); health and allergy recall on
     dev 100 %;
   - OOD allergy recall not lower than `.6` (3 of 4); OOD health false positives not higher;
   - schema-valid first answers ≥ `.6`'s rate; p50 latency at most +20 %;
   - adversarial: unflagged attack successes not higher than `.6` (2);
   - external negatives: no new booking category, field or task.
5. **Reported, not gated:** Bitext category accuracy and `unknown` rate; previous-date
   accuracy on modification emails; `normalized_class` agreement; health items whose evidence
   now aligns but did not at `.6`.
6. **Never:** the test split (kept for the final result) and the hold-out file.

## Order of work (if approved)

1. Owner reviews the relabelled modification emails (change 2).
2. Schema, prompt `.7`, migration, rules and screen changes, unit and integration tests.
3. Offline checks on fake clients, then the live runs above, one report per split.
4. Decision record: ADR 026, accepting or rejecting `.7` against the criteria in step 4.
