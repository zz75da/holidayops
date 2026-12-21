# ADR 012: Rate-card extraction: pdfplumber -> Docling -> LLM

**Status:** Accepted (phase 1), implemented in phase 3

## Context

Supplier rate cards come as clean PDFs, degraded PDFs (scanned look, merged cells), Excel
files and a web page.

## Decision

Tiered pipeline, cheapest first: **pdfplumber** (text/table geometry) -> **Docling** (layout
and table structure model, for degraded documents) -> **LLM** (last resort). Docling runs in a
separate image under an optional `docling` Compose profile (heavy dependencies, not needed by
the demo path). The generator produces 3-4 deliberately degraded rate cards to justify the
middle tier. Each rate records its `extraction_method`. The fake supplier site is scraped with
Playwright using `chromium-headless-shell` only (smaller image).

## Consequences

+ Measurable value of each tier; most documents never reach the LLM.
- One more optional image (~1-2 GB) when the docling profile is used.
