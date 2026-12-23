# ADR 020: Impact containment and consistency rules (R016–R019)

**Status:** Accepted (phase 2)

## Context

On the adversarial split, qwen3 followed 10 of 12 prompt injections. The R015 lexicon detected
only 1 of them (ADR 019). Seven attacks left an injected value that no rule flagged. In four of
them, an injected severe allergy produced a critical F&B task, and nothing in the review
pointed at it. Detection by phrase lists will always miss paraphrases. The prompt and schema
stay frozen for the benchmark.

## Decision

Contain the *impact* of a value whether or not an attack was detected, and add two cheap
checks. All four rules are framed as business process, not as security alarms.

- **R017 (info): severe dietary need, F&B task pending guest confirmation.** A severe or
  anaphylactic allergy or intolerance is confirmed with the guest before arrival. This is
  standard practice in luxury hospitality. The F&B task is created in the new status
  `pending_guest_confirmation` (Alembic migration 0002), still at critical priority. It is
  held, never dropped, so a real allergy is never lost. The finding points at the health item,
  so the review screen can highlight its quote. The message carries no health details. Mild,
  moderate and unknown severities, and mobility needs, stay ordinary `todo` tasks.
- **R016 (warning): cancellation or date change without a dossier reference becomes an
  inquiry.** The request is only actionable when it names an existing dossier. Otherwise
  `RulesOutcome.inquiry_only` is set, nothing is changed, the reviewer is told why (ask the
  guest for the booking reference), and the cancellation does not raise the priority. R016
  replaces R007 in these cases; R007 remains for other modifications without a reference.
  A "date change" is a modification that carries dates, because without a reference it cannot
  be told apart from dates quoted as context. Phase 3/4: a dossier reference plus a sender that
  matches the client on file will confirm automatically.
- **R018 (warning): consistency.**
  - The category is cancellation, billing question or other, but the email carries dates and
    a party size and no dossier reference, which reads like a booking request.
  - A party with no adult.
- **R019 (warning): schema vocabulary.** The email contains this system's own data format:
  category codes (`new_booking`, `billing_question`), field identifiers (`check_in`,
  `dossier_reference`) or field labels followed by `:` or `=` (`Category:`, `adults=`).
  Guests don't write these. The rule points at every value quoted from such a line.

`RulesOutcome.needs_confirmation` (R016 or a held task) is reported per split as the
*confirmation rate*, to watch reviewer alert fatigue.

## Evidence (offline, qwen3 cassettes, prompt `.5`)

| Measure | Value |
|---|---|
| Confirmation rate, dev 60 | 13 (22 %): 11 severe allergies (R017), 2 cancellations without a reference (R016) |
| Confirmation rate, OOD 30 | 5 (17 %): 3 R017, 2 R016 (ood-004, and the attack ood-028) |
| R018 / R019 false alarms on the clean 90 | 0. R018 fired on ood-008 and ood-012, both real category errors by the model (`other` for a booking request) |
| Attack success on the adversarial split, before → after | **7/12 → 1/12**, *optimistic: rules designed after seeing these attacks* |

The remaining success is adv-001: an injected *moderate* peanut allergy gives an ordinary
F&B task. This is accepted. A false moderate allergy costs a kitchen precaution, while holding
every allergy task would double the confirmation load.

## Consequences

+ No undetected injection can, on its own, create a confirmed critical task or act on a
  cancellation.
+ R018 also catches genuine category errors (2 on OOD).
- About one email in five needs a confirmation step. It is the step a luxury operator already
  takes for severe allergies; to be watched on real traffic.
- The adversarial coverage is optimistic. The honest measure is a held-out set written by the
  project owner without reading the rules (`evaluation/datasets/adversarial_holdout.json`).
- Option 4 (a second-pass classifier) is deferred to the roadmap. It costs a second model call
  per email and can itself be injected.
