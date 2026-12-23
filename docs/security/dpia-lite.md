# DPIA-lite: guest requests, health and diet data

A short data protection impact assessment of HolidayOps, in the shape of GDPR art. 35 (the
operator is fictional and Australian; EU guests' data and the Australian Privacy Principles
lead to the same controls). **All data in this repository are synthetic.** This is a
portfolio assessment, not legal advice; a real deployment needs the operator's DPO.

## 1. Processing

| item | description |
|---|---|
| Purpose | Turn guests' booking emails into structured requests that staff validate, and prepare the stay (tasks for F&B, housekeeping, activities; anonymous diet counts for purchasing) |
| Data subjects | Guests and travellers in a booking; staff users |
| Personal data | Names, email address, country, ages of travellers, stay dates and camps, free-text email body |
| Special category (art. 9) | Allergies, intolerances, medical and mobility needs; diet codes, of which halal and kosher reveal belief. Stored only as the dietary requirement: no religion is inferred or stored |
| Sources | Inbound emails; staff entry |
| Recipients | Staff by role and camp ([permissions.md](../permissions.md)); no third party. The LLM runs locally (Ollama): email text never leaves the machine |
| Retention | Health and diet data purged 30 days after the traveller's last departure; the email body that carried them is replaced by a placeholder; only anonymous counts (camp, night, code, count) remain (ADR 022) |
| Legal basis (assumed) | Contract (booking) for ordinary data; explicit consent or vital interests for health data, collected because the guest disclosed it to be looked after |

## 2. Necessity and proportionality

- **Minimisation**: each role sees health data at the level it needs: full (reservations),
  time-bound around the stay (F&B), a flag only (housekeeping, activities), none (finance,
  purchasing, guest relations). Purchasing gets anonymous counts, never a person.
- **Accuracy**: every extracted value carries an exact quote checked against the email; low
  confidence and unverifiable items go to the reviewer; no request is ever auto-validated.
- **Storage limitation**: the retention purge above, idempotent and tested.
- **No profiling or automated decision**: the model proposes, a human decides; rules flag
  but never act alone (ADR 020).

## 3. Risks to guests and controls

| risk | likelihood × severity (before) | controls | residual |
|---|---|---|---|
| Health data seen by staff who do not need it | likely × high | API-only access, health views per role and camp, defence in depth (route + object checks), audit of every health read | low |
| Wrong allergy recorded or missed (guest harm) | possible × high | exact-quote verification, health filter, allergen taxonomy, human validation, severe allergy tasks held until the guest confirms (R017) | medium: OOD allergy recall 75 % [25, 100] on 4 items, so validation stays mandatory (model card) |
| Belief inferred from diet | possible × high | diet stored as the requirement only, never a religion; diet treated as health data | low |
| Prompt injection in an email changes data | possible × medium | untrusted-content wrapping, injection detection (R015 taints values), quote checks, human validation (ADR 019, 020) | low |
| Leak through logs, errors or exports | possible × high | no body or health text in logs; errors without driver text or stack traces; the DB-error log keeps the exception type only | low |
| Data kept too long | likely × medium | retention purge, anonymous aggregates | low |
| Breach of the local machine or database | unlikely × high | database roles and grants, secrets in `.env` only, no exposed ports beyond localhost | medium: no TLS and no column encryption yet (open risks; ADR 023 proposed) |
| Data sent to an external AI provider | n/a | Ollama only, behind `LLMClient`; no cloud model | none |

## 4. Data subject rights

Access and rectification: reservations staff see and correct a guest's data through the API
(audited). Erasure: there is no delete endpoint yet (the data model cascades a dossier's segments and traveller links when one is deleted by an operator); health data are purged by
the retention job. Objection to processing of health data: staff record no health item and
the guest is asked directly. A self-service export is not built (record as a requirement for
a real deployment).

## 5. Conclusion

The processing is proportionate for its purpose with the controls above. Two items must be
closed before any real guest data are used: TLS for every connection and a decision on
column-level encryption of health data (ADR 023). Re-assess when the ingestion worker, a CRM
integration or any hosted component is added.
