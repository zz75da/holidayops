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

## Consequences

+ Every field is traceable to the text; misalignments are measurable in the evaluation.
- Fuzzy matching can accept a paraphrase: the threshold is reported with its error rate.
