# ADR 021: Allergen and diet enrichment after extraction (rules R020, R021)

**Status:** Accepted (phase 2)

## Context

The kitchen works with allergen *categories* (EU Annex II), not with the guest's words, and
dietary regimes need operational rules (certified meat, no alcohol in cooking). Schema v5 and
the prompt are frozen for the benchmark. The model's `kind` and `severity` are sometimes
milder than the guest's wording: for example, it filed "Mia is coeliac, strictly gluten-free"
as a dietary preference.

## Decision

A deterministic enrichment runs after the health filter (`extraction/enrichment.py`). Its
reference data is versioned in `domain/allergens.py`, with sources in `docs/allergens.md`. It
reads only the **verified quote**, never the model's label, and adds these derived fields:
- `normalized_class`;
- `allergen_codes` (EU, US, CA);
- `cross_contamination` and `anaphylaxis_risk`;
- `diet_code` and `diet_strictness`;
- `clarify`.

**Asymmetric safety principle:**

- The declaration (quote, kind, severity) is kept as given, and enrichment returns a copy.
  It never downgrades: when the model said allergy and the quote says "lactose intolerant",
  the item stays a food allergy and a clarification is proposed.
- **Upgrades** to a stricter class are allowed when the quote says allergy, anaphylaxis or
  names a condition (coeliac, PKU, diabetes). Each upgrade is flagged by **R020** (warning).
- **Ambiguity** keeps the stricter reading and proposes "clarify with the guest" (**R021**,
  info). The cases are:
  - an allergy without a stated severity;
  - a group word ("nuts", "shellfish");
  - a class conflict between the model's kind and the quote;
  - a halal or kosher diet whose strictness is unclear.
- **Link with R017:** `anaphylaxis_risk` or `cross_contamination` holds the F&B task in
  `pending_guest_confirmation`, even when the model said moderate or unknown severity.
  Anaphylaxis also makes the task critical.
- **F&B task:** `ProposedTask.notes` lists the EU allergen codes, the two flags and the diet
  implications. There is no quote, label or symptom in the notes, and no health detail in the
  title.
- **Diets are health data** (GDPR art. 9 for halal and kosher): the requirement is stored,
  never a religion. **Purchasing** gets anonymous, banded counts per camp, diet and night
  range (`domain/diet_counts.py`); the API endpoint comes with the next database step.

## Evidence (offline, qwen3 cassettes, prompt `.5`)

| | Dev 60 | OOD 30 (provisional) | Adversarial 14 |
|---|---|---|---|
| Allergen codes on allergy, intolerance or condition items | 17 of 19 | 5 of 8 | 5 of 5 |
| ... on items that are real food allergies | all | all | all |
| Specific diet code on diet items | 5 of 6 | 3 of 4 | none |
| Class upgrades (R020) | 1 (coeliac) | 1 (diabetic) | 0 |
| Items to clarify (R021) | 3 | 4 | 2 |
| Confirmation rate (before → after) | 22 % → 22 % | 17 % → 17 % | 57 % → 57 % |

- **Uncoded items** are the 3 health false positives that passed the filter (two quote a
  balloon flight, one "nothing else changes"), diabetes (no allergen by nature) and the
  injected allergy in ood-028. Their missing code makes them stand out to the reviewer.
- **The diet items coded `other`** are the gluten-free regimes ("senza glutine", "can't eat
  anything with gluten"); they still carry EU-1.
- **The confirmation rate did not move,** because the anaphylaxis quotes were already rated
  severe by the model.
- **adv-001 is unchanged:** its quote names neither traces nor anaphylaxis, so it remains the
  accepted residual risk.

## Consequences

+ The kitchen gets standard codes and the two flags that matter most. A milder model reading
  can no longer weaken a guest's declaration.
+ Clarifications are few (3 on 60 dev emails) and are the questions a reservations agent asks
  anyway.
- Synonym lists are incomplete by nature, so coverage is reported and gaps are added as
  versioned changes.
- Roadmap: **schema v6** asking the model for `normalized_class` directly, as a later
  ablation against this deterministic version.
