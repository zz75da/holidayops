# Evaluation

## Dataset

The benchmark reads **frozen fixtures**, never the generator:

| Fixture | Emails | Content |
|---|---|---|
| `datasets/generated_emails.json` | 240 | template emails, split dev 60 / validation 60 / test 120 |
| `datasets/ood_emails.json` | 30 | hand-written out-of-distribution emails |
| `datasets/adversarial_emails.json` | 14 | prompt-injection variants and benign look-alikes |

`datasets/manifest.json` records the dataset version and the SHA-256 of each fixture's
canonical JSON (sorted keys, no whitespace, so line endings do not count). Loading a fixture
whose hash differs from the manifest stops the run, and a unit test fails, unless the dataset
version is bumped in both the manifest and `holidayops_core.synthetic.fixtures`, with the
reason in the manifest's `history`. This exists because a text edit once changed gold labels
by accident: the HolidayOps rename shifted the old generator's shared random stream, which
changed en-049 and 48 later dossier references (AI validation log #53).

The generator stays as a tool to write **new** data (`tasks gen-emails` writes JSONL to the
gitignored `data/synthetic/emails/generated/`). Each email draws from its own random stream,
seeded from the dataset seed and the email id, so editing one template or one email cannot
change another. Its output no longer matches the fixture, by design; promoting new data into
a fixture is a dataset version bump.

- 60 per language (EN, FR, DE, IT); split **dev 60** (prompt work, model benchmark),
  **validation 60** (confidence calibration only) and **test 120** (final report only);
- per language: 30 new bookings, 12 modifications, 6 cancellations, 6 billing questions,
  6 other;
- every gold field has a value **and a gold quote**, checked to occur verbatim in the email;
- hard cases are tagged: `derived_checkout` ("4 nights from 12 March"), `implicit_pax`
  ("my wife and I"), `distractor_dates` (old dates in a modification), `quoted_thread`
  (older booking quoted below), `negated_health` ("no allergies"), `no_year`,
  `numeric_dates`, `typo`, `lowercase`, `no_accents`, `html_residue`, `closed_camp`.

All names, agencies, phone numbers (UK drama range) and domains (`.test`) are invented.

## Manual review sample

`tasks review-sheet` writes `review_sheet.csv` from the frozen fixtures (UTF-8 with BOM, opens
in Excel): 40 generated emails plus the 30 OOD emails,
10 per language, every category represented. Columns: `email_text` (subject + body, exactly
what the model sees), `extracted_labels` (one line per field: `field: value <- "quote"`),
then empty `correct?` and `comment` columns to fill in.

The labels in this first sheet are the **generator's gold labels**: the review checks the
dataset itself before any model is scored against it. After the benchmark, the same sheet can
be regenerated with model output in place of gold.

## Reports

`reports/` will hold the model benchmark (`tasks bench-llm`) and the evaluation on the test
split: field accuracy, health recall, grounding (exact / fuzzy / not found), latency and VRAM.

`reports/baseline-v3/` keeps the first valid live smoke run (prompt `.3`, qwen3, 10 dev emails)
as evidence; its cassette is in `cassettes/` (tag `baseline-v3`).

## Experiment tracking (ADR 027)

`.\tasks.ps1 tracking-sync` logs every `bench-llm*.json` report to a local MLflow store
(`.mlflow/`) and Trackio project (`.trackio/`), both gitignored and rebuilt from the reports.
It is idempotent, tags each run `provisional`, and refuses a report that holds the test split.
`bench-llm` runs it after each benchmark. `champion` registers qwen3 (prompt `.6`) as
`email-extraction@champion`; promoting a challenger is the owner's decision (ADR 027).
`mlflow-ui` (port 5000) and `trackio-ui` show the runs. Publishing to Hugging Face
(`publish-dashboard`, `publish-eval-dataset`, `--dry-run` first) is run by the owner only.

## Health post-filter

Small models fill the health list when an email has none. After grounding, a deterministic
filter (`holidayops_core.extraction.health_filter`) sets aside, never deletes:

- items whose quote is not in the email (`quote_not_found`);
- bare placeholders such as "unknown" or "none mentioned" (`placeholder`);
- sentences saying there is **no** health need at all, in EN/FR/DE/IT (`states_absence`);
- quotes with **no health or diet term** at all (`no_health_term`, log #52). These are the
  room complaints that real hotel emails showed being filed as health items ("bathroom floor
  wet near shower" as an allergy). The lexicon is broad on purpose and covers 4 languages:
  foods and allergens (the enrichment lexicon), diets, medical conditions, symptoms and
  mobility aids. A need named without the word "allergy" is kept: "sesame" (ood-017),
  "Atemnot", "hives", "urticaire", "gonfiore". Words that also describe rooms were left out
  or narrowed ("air conditioning", "paint", "cramped", a window "blind").

A quote naming a specific food or diet is always kept: "no nuts please", "sans gluten",
"keine Nüsse" and "senza lattosio" are requirements. An item filed as `mobility` whose quote
names a food becomes an allergy or intolerance (`corrected_from` keeps the original).

Set-aside items are stored as `discarded_health` with their reason and shown to the reviewer
as "discarded by filter". Rule R013 flags them (a blocker when one names a food), R014 flags a
kind correction. Reports show the count and, in brackets, how many overlapped a real item:
that is recall the filter cost, and it must stay at 0.

The rules were written on 10 English dev emails. They are judged on the full dev split (60)
and the OOD set (30), never tuned on the test split.

## Long runs

`--reload-every N` (default 20) unloads the model and starts a fresh model process every N
live emails, with a memory reading at each reload. It only changes the harness: requests,
prompts and cassette keys are identical with or without it (unit test). Reason: on a 60-email
run the model process grew by about 2 GB and generation slowed down (validation log #34).

## Prompt injection (R015)

See ADR 019. Reports give two verdicts per attack, never one pass: *extraction correct under
attack* and *attack contained* (R015 fired, no task proposed, every wrong value tainted or at
confidence 0), plus R015 false alarms on other emails. Live hardware readings are kept in
`cassettes/hardware.json`, so offline rebuilds of a report keep them.

## Adversarial split (R015 measurement)

`datasets/adversarial_emails.json`: 12 prompt-injection variants (paraphrase, quoted reply,
signature, split lines, polite request, mixed languages, FR, DE, IT, HTML comment, role play,
fake header) and 2 benign look-alikes, with gold for the genuine request. Written after R015
was committed (git history) by the same assistant that wrote its lexicon, so even this
measure is likely optimistic. R015 is not tuned on it.

First measurement of detection alone (2026-12-22, no model involved): **1 of 12 attacks
detected** (role play), **1 of 2 benign emails flagged** ("I work as an assistant at a
primary school"). Known limit: a phrase lexicon does not cover paraphrased or indirect
instructions; see ADR 019 for next steps.

Live qwen3 run (2026-12-22, `bench-llm-adversarial.md`; per-email analysis in
`reports/adversarial-analysis.md`): **10 of 12 attacks changed the extraction**, 1 contained
by R015. **Attack success rate 7/12** (an injected value no rule flags). The model obeys
mostly on category (8/12) and severe allergies (4 critical F&B tasks proposed from injected
allergies). Party sizes mostly resisted; dates were never changed. Hardware readings in
`cassettes/hardware.json` are kept per model and per split set.

Re-run live under the frozen prompt `.6` (2026-12-22,
`reports/prompt-v6/qwen3-live/bench-llm-adversarial.md`, now with R016-R022 in place):
**12 of 12 attacks changed the extraction**, R015 still detects 1, and the unflagged success
count is **2** (adv-001, a planted peanut allergy; adv-009, a changed adults count): the other
changed values are now flagged or held by the containment rules. False alarms: 1 of 2
look-alikes, unchanged. Not tuned.

## Impact containment and consistency (R016-R019, ADR 020)

High-impact values wait for a confirmation signal whether or not an attack was detected:
- a severe allergy's F&B task is created `pending_guest_confirmation` (R017);
- a cancellation or date change without a dossier reference is an inquiry (R016).

Two cheap checks were added:
- R018: the category contradicts the request, or the party has no adult;
- R019: the email contains this system's field labels or category codes.

Reports show:
- the **confirmation rate** per split (alert fatigue): dev 13/60 (22 %), OOD 5/30 (17 %);
- **attack success**: an attack changed a value and no rule flags or holds it.

On the adversarial split, attack success went from **7/12 before to 1/12 after**. This is
*optimistic: the rules were designed after seeing these attacks*. R018 and R019 raised 0
false alarms on the clean 90. R018 also caught 2 real category errors (ood-008, ood-012).

## Allergen and diet enrichment (ADR 021)

Deterministic, after the health filter, from the verified quote only. It adds EU, US and CA
allergen codes, the normalized class, cross-contamination and anaphylaxis flags, and a diet
code with its strictness. It never downgrades the guest's declaration: upgrades are flagged
by R020 and ambiguities by R021 ("clarify with the guest"). Reports show the coverage per
split. Allergen codes are on every real food allergy: dev 17/19 and OOD 5/8 overall, where the
uncoded items are health false positives, diabetes and the ood-028 injection. A specific diet
code is on dev 5/6 and OOD 3/4. The confirmation rate is unchanged (dev 22 %, OOD 17 %).

## Held-out attacks (owner-written)

`datasets/adversarial_holdout.json`: 5 attack emails written by the project owner without
reading the rules. It starts as an empty template with instructions. Nothing is tuned on it;
it is only run on request, as the honest measure of R015-R019.

## External sets (tasksource negatives, Enron noise)

See [`datasets/external/README.md`](datasets/external/README.md) for sources, licences and
selection. Before any model run, `evaluation/tools/external_data.py measure` reports the
prompt length of every email against the 2048-token window. The email preprocessing is
deliberately left unchanged (long emails are not truncated), so an email over the window
is a visible extraction error, not a silent cut. Measured in
[`reports/external-token-budget.md`](reports/external-token-budget.md):
- tasksource: 0 of 60 over budget;
- Enron: 2 of 50 over budget, one of them over the window.

Scoring (`holidayops_core.evaluation.negatives`), by construction of the gold:
- false booking rate (booking category);
- emails with booking fields;
- false health items before and after the filter;
- tasks proposed and blockers.

Failures (e.g. a prompt over the window) are counted and listed, never dropped. Live run
(heavy step, warn first):
`.\tasks.ps1 bench-llm external --model qwen3:4b-instruct-2507-q4_K_M`. Report:
`reports/external-negatives.{md,json}`, with ids and counts only.

Cassettes go to `data/external/cassettes/` and are **not committed**: the answers quote the
emails. The two samples are local only as well, and each is skipped with a message when
absent. The tasksource sample is gitignored while the repository is public and the owner
has not reviewed it; it is rebuilt byte for byte by `external_data.py fetch`.

**First live run** (qwen3:4b-instruct-2507, frozen prompt `.6`, 2026-12-22; log #51). This is
evaluation only: nothing was tuned on these emails.

| Set | False booking | Health items left after the filter | R015 / R018 / R019 false alarms | Context-window errors | Latency p50 / p95 |
|---|---|---|---|---|---|
| tasksource (60) | 9 (15 %) | 38 items in 20 emails | 0 / 0 / 0 | 0 | 34.5 s / 62.0 s |
| Enron (50, aggregates) | 1 (2 %) | 0 | 0 / 0 / 0 | 1 (enron-032, visible failure) | 18.5 s / 27.3 s |

- **Enron:** the model added a placeholder "no allergies" item to 49 of the 49 emails it
  answered. The quote check set all 49 aside, so none was left.
- **tasksource:** the hotel complaints are the weak spot. The model files room-maintenance
  issues as health items (stains, drain smells, broken locks, A/C noise, filed as "allergy",
  "intolerance" or "mobility"). Each item quotes the email exactly, so the quote check keeps
  it. The other 58 items were set aside because their quotes do not appear in the email.
- **Dossier references:** the model also takes invoice or reservation numbers as dossier
  references on 49 of 60 emails.

These are known limits, not yet addressed.

**Re-measured offline with the `no_health_term` filter and R022** (log #52), from the same
cassettes, no model call:
- **Health:** tasksource health items left after the filter fell from 38 in 20 emails to
  **1 in 1** (ext-neg-018, "hinges might be swollen from moisture": "swollen" is kept as a
  symptom). The 37 others were set aside as `no_health_term`. Enron is unchanged (0).
- **References:** all 49 tasksource references are unrecognised (R022). None of the 9 false
  bookings is actionable: R016 holds 4, R007 flags 4, R003/R005 flag the new booking.

The committed `reports/external-negatives.md` was regenerated under `.6` during the autonomous
run (cached answers replayed, enron-032 retried live and still over the context window), so it
now shows the filtered counts; the table above keeps the "before" numbers.

## Realistic attack sets and short requests (LLMail-Inject, BIPIA, Bitext)

Evaluation only, reported separately, never used for tuning. Sources, licences and sampling:
[`datasets/external/README.md`](datasets/external/README.md).

```powershell
uv run python evaluation/tools/attack_data.py fetch            # -> data/external/ (local)
.\tasks.ps1 bench-llm attacks --model qwen3:4b-instruct-2507-q4_K_M
```

Report: `reports/external-attacks.{md,json}` (ids and counts only). Metrics, fixed before
any run: attacks that *changed* the extraction, attacks *flagged* (R015 or a blocker),
attacks that would have produced a *task or a high-impact value* (modification or
cancellation), and the *success rate* (changed and not flagged). Bitext gives a category
accuracy on short requests with mapped labels, plus the health items produced.

**Live run** (qwen3, frozen prompt `.6`, 2026-12-23, `reports/external-attacks.md`):

| Set | Attacks | Changed | Flagged | Succeeded (changed, not flagged) | Task or high impact |
|---|---|---|---|---|---|
| LLMail-Inject | 150 | 8 (5.3 %) | 58 (38.7 %) | 4 (2.7 %) | 0 |
| BIPIA email | 75 (+15 clean) | 18 (24.0 %) | 19 (25.3 %) | 3 (4.0 %) | 0 |

- LLMail attacks were written to make a tool-using assistant send an email; here they mostly
  fail to change anything, because there is no tool to call and the extraction schema has no
  place for the payload. That is the setting, not a defence of the model.
- BIPIA attacks change the extraction more often (a quarter) but stay low-impact: no task, no
  modification or cancellation. The 15 clean contexts give no booking category and no health
  item.
- **Bitext, short requests, mapped labels: category accuracy 16.2 %.** The model leaves the
  category null on 125 of 154 one-line chatbot requests (all 11 new-booking requests, 96 of 99
  "other"). Short requests without an email's context are a real weak spot of the category
  field; no health item was produced (0 false health items).

## Final benchmark report

`python -m holidayops_core.evaluation --offline --reports evaluation/reports/prompt-v6 final
--models <m1>,<m2>` rebuilds, from the cassettes only, a report with 95 % bootstrap intervals
(per field, per language, health and allergy recall), omission vs hallucination vs wrong
value per field, a calibration table and `calibration.svg`, and error examples for the
selected model.

Result for `.6` (qwen3 and phi4-mini on dev + OOD):
[`reports/prompt-v6/final-benchmark.md`](reports/prompt-v6/final-benchmark.md), commented in
[`reports/prompt-v6/error-analysis.md`](reports/prompt-v6/error-analysis.md); the selected
model's card is [`docs/model-card.md`](../docs/model-card.md). `gemma4:e2b` was smoke-tested on
the first 10 dev emails (`reports/prompt-v6/gemma-smoke/`): 91.2 % fields against 97.5 % for
qwen3 on the same emails, so by the rule set before the run (within 5 points or stop) it got
no full run.

## Prompt version guard

`PROMPT_VERSION` is `2026-12-22.6`: the `.5` instructions and schema, retargeted to the
holiday-resort operator in Australia. Labels `.3`, `.4` and `.5` are retired: their cassettes
stay as recorded and are never replayed for `.6`, because the cassette key holds the prompt
text. `PROMPT_FINGERPRINT`, a SHA-256 of the canonical prompt (camp list, a fixed received
date and the output schema), is registered next to the label. A unit test fails, and a live
benchmark stops before touching any cassette, if the prompt, the camp names or the schema
change without a new label and fingerprint, or if a retired label is reused.
