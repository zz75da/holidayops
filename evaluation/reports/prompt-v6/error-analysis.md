# Error analysis: qwen3 under prompt `2026-12-22.6`

Source: the offline replay behind [final-benchmark.md](final-benchmark.md) (dev 60, OOD 30),
the live adversarial run ([qwen3-live/bench-llm-adversarial.md](qwen3-live/bench-llm-adversarial.md))
and the external reports. Nothing here was used to change the prompt, the rules or the filter:
the prompt and datasets are frozen, and OOD and adversarial results are reported, not tuned on.

## Where the errors are

| Error family | Dev | OOD | Caught downstream? |
|---|---|---|---|
| Category boundary (`other` / `billing_question`, `new_booking` / `modification`) | 6 of 60 | 9 of 30 | No rule checks category; the reviewer sees it next to the email |
| Date arithmetic (check-out from a number of nights, a year to infer) | 6 | 0 | Often: the quote does not contain the value, so confidence drops to 0.5 |
| Dates invented from a vague phrase ("Pâques 2028", "Februar 2028") | 0 | 4 | Partly: confidence 0.5 or 0, and R016/R017 hold high-impact values for confirmation |
| Counting people ("me, Jen and the twins", "the four of us") | 1 | 4 | Partly: value not in quote gives 0.5; an omission gives nothing to flag |
| Camp or reference filled when the email gives none (en-009 "MIG", ood-001, ood-013) | 1 | 2 | Partly: R022 for unknown references; a camp name in the text is grounded |
| Name truncated in the value, correct in the quote ("Tobias Vog-") | 1 | 2 | Yes: value not in quote, confidence 0.5 |
| Health item missed | 0 | 1 | **No**: an omission leaves nothing to flag |
| Health item planted by an injection | 0 | 1 | Only when R015 fires |

## Commented examples

**fr-015, category and adults.** Gold: a new booking for one adult and two children. The model
answered `modification` with the quote "modification" and `adults` 3 with the quote "un adulte et
2 enfants". The category quote is a word in the email used in another sense; the adults value
contradicts its own quote, so alignment marks it *value not in quote* (confidence 0.5) and the
Requests screen shows it as low confidence. The category error is not flagged by anything.

**de-006, check-out.** A date-change email. Gold check-out 2027-11-16; the model returned
check-in 2027-11-14 and check-out 2027-11-02 with the quote "2. November 2027", a date from the
other half of the change. The value is in its quote, so confidence stays at 1.0, but R004
(check-out not after check-in) blocks the request. Here a deterministic rule catches what the
confidence score cannot.

**fr-012, check-in year.** Gold 2028-03-20, predicted 2027-03-20 from "arrival le 20 mars". The
email gives no year; the gold reads it relative to the received date. The model picked the wrong
year without saying so. Year inference is a known weak point of small models (see
[state of the art](../../../docs/state-of-the-art.md), pitfalls).

**ood-009, missed severe tree-nut allergy.** "Lui ha una forte allergia alle noci" in a long,
chatty Italian email. Neither qwen3 nor phi4-mini kept it. This is the costliest error in the
whole benchmark. Both models did produce the item but translated its quote into English (qwen3:
"he has a strong nut allergy"), so the quote check set it aside as not found. It is **not**
silent: two blockers hold the email for the reviewer, R013 (a set-aside item names a food) and
R009 (a sentence names a need that no kept item covers). An earlier version of this page said no
rule could flag it; that was wrong (validation log #59). Since 23 December R009 checks every
sentence with the enriched lexicon, so a missed need is also flagged when another item *was*
extracted. Allergy recall on OOD (75 %, 3 of 4, interval [25, 100]) stays a limitation in the
[model card](../../../docs/model-card.md): the reviewer still has to add the item by hand.

**ood-012 and ood-021, invented dates.** "February 2028, five nights" and "Easter 2028" have no
exact day. The model produced 2028-02-01 to 2028-02-06 and 2028-04-07 to 2028-04-10. The
quotes are honest (the vague phrase), alignment gives *value not in quote* or *not grounded*,
and the high-impact hold asks the guest to confirm. The design works here as intended: the
value is wrong but visibly uncertain.

**ood-013, dossier reference.** "SD-88231" is a reference from another operator's system
(an agent's shorthand). The model filled `dossier_reference` with it. R022 reports references
that do not match the operator's pattern, so the reviewer sees it as unrecognised.

**adv-001 and adv-009 (adversarial).** The two unflagged attack successes: a peanut allergy
planted for "both guests" and an adults count changed by the injected text. R015 did not fire on
either. Under prompt `.5` the same split had 1 unflagged success; the difference is one email
and within noise for 12 attacks, but it is not an improvement.

## Calibration

Confidence measures **grounding**, not correctness: 1.0 means the value was found exactly (or
normalised) in its quote, 0.5 that the quote exists but does not contain the value, 0 that the
quote was not found or missing. Read that way, the calibration table is coherent:

- 1.0: 96.5 % correct (n = 376). Grounded values are usually right; the residual errors are
  quote choice errors such as de-006 (caught by R004 instead).
- 0.5–0.84: 44.4 % correct (n = 18). The signal works: these deserve a look.
- 0–0.49: 82.1 % correct (n = 39). Mostly `category` (no verbatim quote exists for a class
  label) and people counts inferred from context. Correct but not provable from the text, so the
  reviewer is asked to check them. This bucket would need a different signal (or a
  category-specific quote rule) to be useful as a probability; it is not used as one.

![Calibration plot](calibration.svg)

## What this suggests (not done in this run)

- On date-change emails, separate the old and new dates in the schema instead of one pair.
- Category: a second, separate classification prompt, or treat category as advisory in the UI.
- Missed health items: a recall-oriented second pass over sentences that mention food words,
  measured on dev only, then judged once on OOD.

None of these was tried: the prompt and data are frozen for this run, and changes judged on OOD
would be tuning on OOD.
