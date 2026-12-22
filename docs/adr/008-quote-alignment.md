# ADR 008: Quote alignment for extracted fields (LangExtract-style)

**Status:** Accepted (phase 1), implemented in phase 2

## Context

Every extracted field must carry an exact quote of the email, verified by code, so a human
can check it at a glance and hallucinations are caught.

## Decision

Keep **Pydantic + Instructor** for structured output. Align each quote to the source like
Google's **LangExtract**: (1) exact match after Unicode NFC normalisation, (2) otherwise a fuzzy
match (rapidfuzz partial ratio over a sliding window, threshold calibrated on the dev set);
(3) not found => confidence 0 and **mandatory human review**. Offsets are stored in **Unicode
code points** (Python `str` indices), not bytes, so highlighting works for accented text.
**LangExtract itself was evaluated as an alternative**: attractive (source grounding, visual
review), but it brings its own prompting and provider layer; we only need its alignment idea
inside our existing Pydantic schemas and Ollama client.

## Amendment (phase 2, approved at review): Instructor's pattern, not the Instructor package

**Decision.** Structured output uses **Ollama's native structured outputs** (the Pydantic JSON
schema sent as `format` to `/api/chat`), validated by Pydantic, with **exactly one re-ask**
carrying the validation error when the answer does not validate. The `instructor` package is
not a dependency.

**Why.**
1. **Thinking must be reliably off.** Reasoning models otherwise spend seconds (and tokens) on
   hidden "thinking" before answering, which skews latency and can leak reasoning text into the
   JSON. Ollama's native API takes `think: false`; Instructor talks to Ollama through its
   OpenAI-compatible endpoint, where that switch is not reliably honoured.
2. **Schema-constrained decoding already gives valid JSON** on the native API: Instructor's
   main benefit (retrying until the output validates) shrinks to one re-ask, about 40 lines.
3. **Fewer dependencies**: Instructor would add the `openai` SDK and its transitive packages
   for a single local provider.

**Cost.** We lose Instructor's streaming of partial objects and its multi-provider adapters;
neither is needed. Swapping Instructor in later only touches `OllamaClient`.

Alignment (`holidayops_core.extraction.alignment`): exact, then *normalized* (case, whitespace,
typographic quotes and dashes folded, with an index map back to the original code points), then
fuzzy (`rapidfuzz.fuzz.partial_ratio_alignment`, threshold 0.85, only for quotes of 6+
characters). Confidence = alignment score, halved when the value cannot be read back from its
own quote (e.g. `adults: 3` quoted as "two adults"); 0 when the quote is missing or not found.

## Consequences

+ Every field is traceable to the text; misalignments are measurable in the evaluation.
- Fuzzy matching can accept a paraphrase: the threshold is reported with its error rate.

## Amendment 2026-12-22: generate the evidence before the value (hypothesis)

Observation from three live runs of qwen3:4b-instruct-2507 on the same 10 dev emails:

- prompt `.3` (both keys required, nullable): Ollama emitted `"quote"` before `"value"` in every
  field (its grammar orders required keys alphabetically); field accuracy 91.2 %;
- prompt `.4` (an `anyOf` with an "absent" branch needing only `value`): the model opened every
  field with `"value"` and chose `null` for all of them; field accuracy 38.8 % (log #31).

**Hypothesis:** with constrained decoding the model commits to tokens left to right. Writing the
quote first makes it locate the evidence before it states the value, so the value is read from
the copied span; writing the value first lets it commit to a value (or to `null`) before
looking. Prompt `.5` therefore lists `quote` first in the schema, shows it first in the prompt
examples, and checks the order Ollama actually returned (`quote_order_issues`, reported as
"Quote before value").

This is a hypothesis, not a result: `.3` and `.4` differ in more than key order. A clean
ablation (`.5` with value first, all else equal) is noted for later; it is not run while `.5`
quote-first reaches the `.3` accuracy.

**Result of the `.5` run (same 10 emails):** field accuracy 93.8 % (`.3`: 91.2 %), every field
written quote first. Consistent with the hypothesis, but it also showed that **the schema's
property order does not drive the output order**: Ollama's grammar emits required keys
alphabetically. Fields come out quote first only because "quote" sorts before "value". Health
items come out `kind, label, quote, severity, traveller`: the model states the kind and label
before quoting the evidence. Making health items evidence-first would need a key that sorts
first (for example `evidence`); that is a schema change, left for a decision with the full dev
and OOD results.
