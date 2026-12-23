# ADR 023 (draft): Column-level encryption of health and diet data at rest

**Status:** Proposed. Not implemented, awaiting the owner's decision.

## Context

Health and diet data are protected by three layers today:
- database roles (the back-office role has no `SELECT` on these tables or columns, as tested);
- API-only reads, each one audited;
- retention (ADR 022).

What is still in clear text: a database dump, a backup, a stolen volume, or a person with
direct `api_owner` or superuser access. Encryption at rest of the whole disk is the host's
job (BitLocker, managed disks). The question here is **column-level** encryption of these
fields:
- `traveller_health.label` and `notes`;
- `traveller_health.allergen_codes` and `diet_code`;
- `request_health.items`;
- `service_task_health.notes`;
- the email body.

## Options

| | A. pgcrypto in SQL (`pgp_sym_encrypt`) | B. Application-side (Python `cryptography`, AES-GCM / Fernet), envelope keys | C. Do nothing more (disk encryption + roles) |
|---|---|---|---|
| What is protected | dumps, backups, volume theft | the same, plus a DBA reading tables, and the key never reaches PostgreSQL | volume theft only (if the disk is encrypted) |
| Key exposure | the key is sent in each query: it can appear in `pg_stat_statements` and logs | the key stays in the API process (env or file now, a KMS or Vault later) | none |
| Queries on the data | no index, no `WHERE diet_code = ...`; decrypting in SQL is slow | no SQL filtering on encrypted columns; Purchasing counts move to Python (already the case: `weekly_diet_counts`) | unchanged |
| Effect on the code | migration to `bytea`, SQL functions in every query | an `EncryptedType`-style SQLAlchemy type on about 6 columns, a migration to `bytea`, key rotation | none |
| Retention (ADR 022) | unchanged | can add **crypto-shredding**: drop a per-guest key instead of finding every copy | unchanged |
| Estimated cost | about 1 day | **about 1.5–2 days**: type, migration with data, rotation command, tests for rotation, wrong key and tampering | 0 |
| Main risk | key leaks through logs | key management: losing the key loses the data; the local project needs a documented key backup | a dump read in clear text |

**Draft recommendation:** option B, limited to the free-text and code columns listed above,
with one data key per environment wrapped by a master key from the environment.
- Rotation would be a CLI command.
- Crypto-shredding would be a later step.
- The allergen and diet columns would lose SQL filtering. This is acceptable: aggregation is
  already in Python, and the dietary aggregates are anonymous and stay in clear text.
- Not before the Requests screen: it touches every read path that screen will add.

## Decision

Pending: to be decided by the project owner.
