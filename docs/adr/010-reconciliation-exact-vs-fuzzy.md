# ADR 010: Reconciliation: exact in SQL, fuzzy in Python, never auto-merged

**Status:** Accepted (phase 1), implemented in phases 4-5

## Context

PMS stays, accounting invoices and payments come from three systems with different keys.

## Decision

Exact matches (shared reference) are dbt SQL models (`certain`). Approximate matches
(rapidfuzz on names and dates) are computed in Python and written as `probable` suggestions that
a human must confirm; anything else is `unmatched`. No automatic merge.

## Consequences

+ Deterministic core in SQL, testable with dbt tests; fuzzy logic isolated and reviewable.
- Two code paths to maintain.
