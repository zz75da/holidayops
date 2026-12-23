# ADR 025: A dossier reference counts only when it is recognised (rule R022)

**Status:** Accepted (phase 2)

## Context

On 60 real hotel emails, qwen3 filled `dossier_reference` on 49 of them, with invoice
numbers, reservation numbers from other systems and room numbers. The extractor already
lowered the confidence of a value outside the booking format (`invalid_reference_format`).
But the rules only asked whether a reference was *present*. Any extracted string therefore
made a cancellation actionable (no R016) and raised its priority. A well-formatted reference
that names no dossier did the same: a typo, or an invented "SO-2027-99999" in a crafted email.

## Decision

A dossier reference counts only when it has the booking format (`SO-YYYY-NNNNN`) **and**
names a dossier that exists.

- `evaluate()` takes the dossiers table as `references` (any object answering `in`: a set, or
  a database lookup on `ops.dossier`). Without a table (`None`), no reference is recognised:
  this is the safe default.
- An extracted reference that is not recognised raises **R022** (warning, on
  `dossier_reference`): "unrecognised reference". The value stays in the extraction and is
  shown to the reviewer, but it is ignored for actions:
  - R016 treats a cancellation or date change as having no reference (an inquiry);
  - R018 does the same for its booking-like check;
  - a cancellation's priority is not raised.
- **Offline evaluation** has no database. Its table is the dossiers of the synthetic world:
  every reference the email generator issued and every reference the OOD gold cites
  (`holidayops_core.evaluation.dossiers`). In that world, an email citing a reference is
  about an existing booking, so a correctly extracted reference is recognised, and a
  mistyped or invented one is not. The adversarial and external sets cite no known dossier.

## Consequences

- Fewer actionable requests on junk references. A real but mistyped reference now reaches
  the reviewer as an inquiry with R022, who can correct it.
- The ingestion worker (not built yet) must pass a lookup on `ops.dossier`. It should look
  up the dossiers of the reviewer's camps only, so R022 does not reveal whether a dossier of
  another camp exists.
- Phase 3/4: a recognised reference plus a sender matching the client on file may later
  confirm automatically (already noted at R016). Recognition is the first half of that check.
