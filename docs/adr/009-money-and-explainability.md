# ADR 009: Decimal money and explainable quote lines

**Status:** Accepted (phase 1), implemented in phase 3

## Context

Quotes mix currencies, commissions, net rates, child policies and park fees; every amount
must be explainable.

## Decision

`Decimal` in Python, `NUMERIC(12,2)` amounts and `NUMERIC(18,8)` FX rates in PostgreSQL.
Each quote line stores a JSONB explanation: source rate (and version), rules applied, FX rate
used, calculation steps. Pricing layers are pure functions tested without AI.

## Consequences

+ Auditable amounts; property-based tests possible.
- Slightly more verbose code than floats (intended).
