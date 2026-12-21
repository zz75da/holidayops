# Evaluation

## Dataset

`tasks gen-emails` (or `make gen-emails`) writes 240 synthetic customer emails to
`data/synthetic/emails/generated/{dev,test}.jsonl` (gitignored, regenerated identically from
seed 42):

- 60 per language (EN, FR, DE, IT); split **dev 60** (prompt work, model benchmark) and
  **test 180** (held out for the final report);
- per language: 30 new bookings, 12 modifications, 6 cancellations, 6 billing questions,
  6 other;
- every gold field has a value **and a gold quote**, checked to occur verbatim in the email;
- hard cases are tagged: `derived_checkout` ("4 nights from 12 March"), `implicit_pax`
  ("my wife and I"), `distractor_dates` (old dates in a modification), `quoted_thread`
  (older booking quoted below), `negated_health` ("no allergies"), `no_year`,
  `numeric_dates`, `typo`, `lowercase`, `no_accents`, `html_residue`, `closed_camp`.

All names, agencies, phone numbers (UK drama range) and domains (`.test`) are invented.

## Manual review sample

`tasks review-sheet` writes `review_sheet.csv` (UTF-8 with BOM, opens in Excel): 40 emails,
10 per language, every category represented. Columns: `email_text` (subject + body, exactly
what the model sees), `extracted_labels` (one line per field: `field: value <- "quote"`),
then empty `correct?` and `comment` columns to fill in.

The labels in this first sheet are the **generator's gold labels**: the review checks the
dataset itself before any model is scored against it. After the benchmark, the same sheet can
be regenerated with model output in place of gold.

## Reports

`reports/` will hold the model benchmark (`tasks bench-llm`) and the evaluation on the test
split: field accuracy, health recall, grounding (exact / fuzzy / not found), latency and VRAM.
