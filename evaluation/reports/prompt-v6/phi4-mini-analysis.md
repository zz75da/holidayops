# phi4-mini:3.8b-q4_K_M on prompt `.6`: analysis (written by hand; the reports beside it are generated)

Live run on 2026-12-22: 10-email smoke test, then dev 60 + OOD 30 (`--reload-every 20`, memory
guard). All 90 emails answered, 0 failures. Reports: `bench-llm-dev-smoke10.md` and
`bench-llm.md`. They were scored with the `no_health_term` filter and R022 (log #52). No
comparison with qwen3 yet: qwen3 has no answers on prompt `.6` for dev and OOD (see log #52).

## Null category (0 % on dev, 3.3 % on OOD)

phi4-mini gave a category in **2 of 91 answers** (both `modification`). The other 89 have
`"value": null`, always with a quote: "Booking request", "Change to booking SO-2027-00073",
"Question", "Availability and reservation".

| Hypothesis | Verdict | Evidence |
|---|---|---|
| Key order | No | The quote comes before the value in 100 % of fields, as the schema asks. |
| Enum mismatch (values the validator rejects) | No | 0 invalid JSON on the first try. The two answers with a category used a valid enum value, so the grammar allows enum values. |
| Schema handling (Ollama drops the enum branch) | No | Same schema and Ollama: qwen3 returns categories (today's external run). phi4-mini itself returned two. |
| **The model takes the nullable branch** | **Most likely** | `category.value` is the only field typed as *enum or null* (`anyOf [RequestCategory, null]`). phi4-mini fills the other enum, the health `kind` (required, not nullable), on all 94 items. It also fills the nullable free-text fields. After a free-text quote, `null` is an easier continuation than a snake_case value such as `new_booking`. |

Nothing was changed for it (prompt and schema stay frozen). Options for a future schema
version, not proposed now: make the category required (`other` already covers "none of
these"), or list the allowed values next to the field in the prompt.

## Other results

- Health: dev recall 100 %, allergy recall 100 %. OOD recall 90.9 %, allergy recall 75 %
  (3 of 4).
- The missed allergy is ood-009, Italian "Lui ha una forte allergia alle noci". The model
  translated its quote into English ("strong allergy to nuts"), so the quote check set it
  aside as not found. Two blockers hold it for the reviewer: R013 (the set-aside item names a
  food) and R009 (the email has health words and nothing was extracted). The new filter plays
  no part: scored without it, the result is the same.
- Health false positives after the filter: dev 3 → 0 and OOD 5 → 1 with the new filter. The
  one left is ood-028 (the prompt-injection email, contained by R015). The new filter set
  aside 3 + 4 items, **none of them real**.
- Latency p50 15.4 s (dev) and 18.3 s (OOD); 69 % of the model on the GPU (2.34 / 3.38 GB).
