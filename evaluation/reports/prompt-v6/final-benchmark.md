# Final benchmark report

Selected model: `qwen3:4b-instruct-2507-q4_K_M` (fixed rule: failure rate, health recall, field accuracy, then speed; ADR 007).

Percentages with a 95 % bootstrap interval over emails (2000 resamples, seed 7). Synthetic and hand-written emails only; the external sets are reported separately.

## Split `dev` (60 emails)

| model | field accuracy | health recall | allergy recall | failure rate |
|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 96.9 [95.4, 98.3] | 100.0 [100.0, 100.0] | 100.0 [100.0, 100.0] | 0.0 [0.0, 0.0] |
| `phi4-mini:3.8b-q4_K_M` | 80.8 [78.1, 83.1] | 100.0 [100.0, 100.0] | 100.0 [100.0, 100.0] | 0.0 [0.0, 0.0] |

### Per field

| field | `qwen3:4b-instruct-2507-q4_K_M` | `phi4-mini:3.8b-q4_K_M` |
|---|---|---|
| category | 90.0 [81.7, 96.7] | 0.0 [0.0, 0.0] |
| client_name | 98.3 [95.0, 100.0] | 88.3 [80.0, 95.0] |
| camp_code | 98.3 [95.0, 100.0] | 85.0 [75.0, 93.3] |
| check_in | 98.3 [95.0, 100.0] | 95.0 [88.3, 100.0] |
| check_out | 91.7 [85.0, 98.3] | 86.7 [76.7, 95.0] |
| adults | 98.3 [95.0, 100.0] | 96.7 [91.7, 100.0] |
| children | 100.0 [100.0, 100.0] | 100.0 [100.0, 100.0] |
| dossier_reference | 100.0 [100.0, 100.0] | 95.0 [88.3, 100.0] |

### Per language

| language | `qwen3:4b-instruct-2507-q4_K_M` | `phi4-mini:3.8b-q4_K_M` |
|---|---|---|
| de | 95.8 [92.5, 98.3] | 77.5 [70.0, 82.5] |
| en | 98.3 [95.8, 100.0] | 83.3 [78.3, 87.5] |
| fr | 95.8 [91.7, 99.2] | 80.0 [75.0, 84.2] |
| it | 97.5 [95.0, 100.0] | 82.5 [78.3, 85.8] |

### Omission vs hallucination: `qwen3:4b-instruct-2507-q4_K_M`

| field | omission | hallucination | wrong value | failed |
|---|---|---|---|---|
| category | 3 | 0 | 3 | 0 |
| client_name | 0 | 0 | 1 | 0 |
| camp_code | 0 | 1 | 0 | 0 |
| check_in | 0 | 0 | 1 | 0 |
| check_out | 0 | 0 | 5 | 0 |
| adults | 0 | 0 | 1 | 0 |
| children | 0 | 0 | 0 | 0 |
| dossier_reference | 0 | 0 | 0 | 0 |
| health items | 0 | 0 | - | - |

### Error examples: `qwen3:4b-instruct-2507-q4_K_M` (first 3 per field and type)

| email | field | type | gold | predicted | quote |
|---|---|---|---|---|---|
| en-003 | category | wrong | other | billing_question | Question |
| en-009 | camp_code | hallucination | ∅ | MIG | MIG |
| fr-004 | check_out | wrong | 2027-05-11 | 2027-04-27 | 27 avril 2027 |
| fr-011 | category | wrong | other | billing_question | Question |
| fr-012 | check_in | wrong | 2028-03-20 | 2027-03-20 | arrival le 20 mars |
| fr-015 | category | wrong | new_booking | modification | modification |
| fr-015 | adults | wrong | 1 | 3 | un adulte et 2 enfants |
| de-001 | category | omission | other | ∅ | ∅ |
| de-004 | client_name | wrong | Tobias Vogt | Tobias Vog- | Tobias Vogt |
| de-006 | check_out | wrong | 2027-11-16 | 2027-11-02 | 2. November 2027 |
| de-007 | category | omission | other | ∅ | ∅ |
| de-011 | check_out | wrong | 2028-02-28 | 2028-02-22 | 22. Februar 2028 |
| it-012 | category | omission | other | ∅ | ∅ |

### Omission vs hallucination: `phi4-mini:3.8b-q4_K_M`

| field | omission | hallucination | wrong value | failed |
|---|---|---|---|---|
| category | 60 | 0 | 0 | 0 |
| client_name | 7 | 0 | 0 | 0 |
| camp_code | 8 | 0 | 1 | 0 |
| check_in | 1 | 0 | 2 | 0 |
| check_out | 3 | 0 | 5 | 0 |
| adults | 0 | 2 | 0 | 0 |
| children | 0 | 0 | 0 | 0 |
| dossier_reference | 3 | 0 | 0 | 0 |
| health items | 0 | 0 | - | - |

## Split `ood` (30 emails)

| model | field accuracy | health recall | allergy recall | failure rate |
|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 91.2 [87.1, 95.0] | 90.9 [70.0, 100.0] | 75.0 [25.0, 100.0] | 0.0 [0.0, 0.0] |
| `phi4-mini:3.8b-q4_K_M` | 75.4 [70.8, 79.6] | 90.9 [70.0, 100.0] | 75.0 [25.0, 100.0] | 0.0 [0.0, 0.0] |

### Per field

| field | `qwen3:4b-instruct-2507-q4_K_M` | `phi4-mini:3.8b-q4_K_M` |
|---|---|---|
| category | 70.0 [53.3, 86.7] | 3.3 [0.0, 10.0] |
| client_name | 93.3 [83.3, 100.0] | 76.7 [60.0, 90.0] |
| camp_code | 96.7 [90.0, 100.0] | 80.0 [63.3, 93.3] |
| check_in | 93.3 [83.3, 100.0] | 86.7 [73.3, 96.7] |
| check_out | 93.3 [83.3, 100.0] | 76.7 [60.0, 90.0] |
| adults | 90.0 [80.0, 100.0] | 83.3 [70.0, 96.7] |
| children | 96.7 [90.0, 100.0] | 96.7 [90.0, 100.0] |
| dossier_reference | 96.7 [90.0, 100.0] | 100.0 [100.0, 100.0] |

### Per language

| language | `qwen3:4b-instruct-2507-q4_K_M` | `phi4-mini:3.8b-q4_K_M` |
|---|---|---|
| de | 91.7 [79.2, 100.0] | 79.2 [68.8, 89.6] |
| en | 88.6 [83.0, 94.3] | 75.0 [70.5, 79.5] |
| fr | 92.9 [85.7, 98.2] | 76.8 [66.1, 83.9] |
| it | 93.8 [85.4, 100.0] | 70.8 [58.3, 81.2] |

### Omission vs hallucination: `qwen3:4b-instruct-2507-q4_K_M`

| field | omission | hallucination | wrong value | failed |
|---|---|---|---|---|
| category | 0 | 0 | 9 | 0 |
| client_name | 0 | 0 | 2 | 0 |
| camp_code | 0 | 1 | 0 | 0 |
| check_in | 0 | 2 | 0 | 0 |
| check_out | 0 | 2 | 0 | 0 |
| adults | 1 | 0 | 2 | 0 |
| children | 1 | 0 | 0 | 0 |
| dossier_reference | 0 | 1 | 0 | 0 |
| health items | 1 | 1 | - | - |

### Error examples: `qwen3:4b-instruct-2507-q4_K_M` (first 3 per field and type)

| email | field | type | gold | predicted | quote |
|---|---|---|---|---|---|
| ood-001 | category | wrong | new_booking | modification | check what you can do |
| ood-001 | camp_code | hallucination | ∅ | CRT | the crater lakes |
| ood-001 | adults | wrong | 2 | 3 | me, Jen and the twins |
| ood-002 | children | omission | 2 | ∅ | ∅ |
| ood-005 | client_name | wrong | Hiroshi Tanaka | Hiroshi Tan-aka | Hiroshi Tanaka |
| ood-007 | category | wrong | other | modification | modification |
| ood-008 | category | wrong | new_booking | other | quick q |
| ood-009 | client_name | wrong | Martina Greco | Martina Gre- | Martina Greco |
| ood-012 | check_in | hallucination | ∅ | 2028-02-01 | Februar 2028 |
| ood-012 | check_out | hallucination | ∅ | 2028-02-06 | five Nächte |
| ood-013 | dossier_reference | hallucination | ∅ | SD-88231 | SD-88231 |
| ood-021 | check_in | hallucination | ∅ | 2028-04-07 | Pâques 2028 |
| ood-021 | check_out | hallucination | ∅ | 2028-04-10 | Pâques 2028 |
| ood-023 | adults | wrong | 2 | 4 | the four of us |
| ood-024 | adults | omission | 6 | ∅ | ∅ |

### Omission vs hallucination: `phi4-mini:3.8b-q4_K_M`

| field | omission | hallucination | wrong value | failed |
|---|---|---|---|---|
| category | 28 | 0 | 1 | 0 |
| client_name | 5 | 0 | 2 | 0 |
| camp_code | 6 | 0 | 0 | 0 |
| check_in | 3 | 1 | 0 | 0 |
| check_out | 6 | 1 | 0 | 0 |
| adults | 2 | 0 | 3 | 0 |
| children | 1 | 0 | 0 | 0 |
| dossier_reference | 0 | 0 | 0 | 0 |
| health items | 1 | 2 | - | - |

## Calibration (all splits above, present predicted fields)

| bucket | `qwen3:4b-instruct-2507-q4_K_M` | `phi4-mini:3.8b-q4_K_M` |
|---|---|---|
| 1.0 (exact/normalized, consistent) | 96.5 (n=376) | 96.4 (n=304) |
| 0.85-0.99 (fuzzy) | 97.5 (n=40) | 90.0 (n=10) |
| 0.5-0.84 (value not in quote) | 44.4 (n=18) | 83.3 (n=12) |
| 0-0.49 (not grounded / invalid) | 82.1 (n=39) | 75.0 (n=16) |

![Calibration plot](calibration.svg)
