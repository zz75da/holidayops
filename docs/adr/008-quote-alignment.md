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

## Implementation note (phase 2): Instructor pattern without the Instructor package

The two mechanisms we wanted from Instructor are implemented directly in
`safariops_core.extraction.extractor` (about 40 lines): a Pydantic schema sent as Ollama's
structured-output `format`, and one **re-ask with the validation error** when the answer does
not validate. The `instructor` package itself is not a dependency because it routes through
Ollama's OpenAI-compatible endpoint (pulling the `openai` SDK), while disabling thinking
(`think: false`) is reliable only on the native API. **To be confirmed at the phase 2 review**;
swapping Instructor in later only touches `OllamaClient`.

Alignment (`safariops_core.extraction.alignment`): exact, then *normalized* (case, whitespace,
typographic quotes and dashes folded, with an index map back to the original code points), then
fuzzy (`rapidfuzz.fuzz.partial_ratio_alignment`, threshold 0.85, only for quotes of 6+
characters). Confidence = alignment score, halved when the value cannot be read back from its
own quote (e.g. `adults: 3` quoted as "two adults"); 0 when the quote is missing or not found.

## Consequences

+ Every field is traceable to the text; misalignments are measurable in the evaluation.
- Fuzzy matching can accept a paraphrase: the threshold is reported with its error rate.
