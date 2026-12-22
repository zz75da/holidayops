# External negative sets

Model `qwen3:4b-instruct-2507-q4_K_M`, frozen prompt and schema; evaluation only (nothing tuned on these).
Gold by construction: no booking, no booking fields, no health items. Ids and counts
only: no email text (the Enron sample is local only; its mirror,
snoop2head/enron_aeslc_emails, shows no licence).

| Set | Emails | Failed | False booking | With booking fields | Health items before filter (emails) | After filter (emails) | With tasks | With blockers |
|---|---|---|---|---|---|---|---|---|
| tasksource | 60 | 0 | 9 (15.0 %) | 49 | 96 (60) | 1 (1) | 0 | 17 |
| enron | 50 | 1 | 1 (2.0 %) | 0 | 49 (49) | 0 (0) | 0 | 1 |

| Set | R015 false alarms | R018 | R019 | Unrecognised references (R022) | Context-window errors | Latency p50 | p95 | max |
|---|---|---|---|---|---|---|---|---|
| tasksource | 0 | 0 | 0 | 49 | 0 | 34.5 s | 62.0 s | 73.6 s |
| enron | 0 | 0 | 0 | 0 | 1 | 18.5 s | 27.3 s | 29.9 s |

## tasksource

- Categories: {'billing_question': 18, 'cancellation': 1, 'modification': 7, 'new_booking': 1, 'null': 2, 'other': 31}
- Booking fields set: {'camp_code': 0, 'check_in': 8, 'check_out': 9, 'adults': 0, 'children': 0, 'dossier_reference': 49}
- Categories of the false bookings: {'cancellation': 1, 'modification': 7, 'new_booking': 1}
- Health items set aside, by reason: {'no_health_term': 37, 'quote_not_found': 58}
- Failed (visible errors): none
- False booking: ext-neg-001 (modification), ext-neg-004 (modification), ext-neg-006 (new_booking), ext-neg-014 (modification), ext-neg-015 (modification), ext-neg-020 (modification), ext-neg-031 (modification), ext-neg-033 (modification), ext-neg-038 (cancellation)
- Health items after the filter: ext-neg-018
- R015 fired on: none
- R018 fired on: none
- R019 fired on: none

## enron (local only: aggregates)

- Categories: {'billing_question': 1, 'modification': 1, 'null': 47}
- Booking fields set: {'camp_code': 0, 'check_in': 0, 'check_out': 0, 'adults': 0, 'children': 0, 'dossier_reference': 0}
- Categories of the false bookings: {'modification': 1}
- Health items set aside, by reason: {'quote_not_found': 49}
- Failed (visible errors): enron-032
  - enron-032: context window full (4104 >= num_ctx 2048): request refused by Ollama
