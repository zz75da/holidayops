# ADR 013: FX rates: open.er-api, then Frankfurter v2, then a local file

**Status:** Accepted (phase 1), implemented in phase 4

## Context

Quotes need USD/EUR/GBP/TZS. No paid API, no key.

## Decision

Primary: `open.er-api.com` (daily, no key, includes TZS). Fallback: **Frankfurter v2**
(`api.frankfurter.dev`, TZS available but **monthly**). Last resort: `data/fx_fallback.csv`.
Each stored rate records its source and date; a monthly rate is flagged as such.

## Consequences

+ Works offline (demo) and without any account.
- Free sources have no SLA; the fallback chain and staleness flag cover it.
