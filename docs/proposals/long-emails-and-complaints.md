# Proposal: emails longer than the context window, and complaints filed as bookings

Status: **proposed**. For the owner's decision before the Requests screen. Nothing is
implemented.

## 1. Emails longer than the 2048-token window

### Evidence

- **Real emails:** 1 of the 50 real Enron emails (enron-032) does not fit. Its prompt is
  4,104 tokens, measured exactly with the Qwen3 tokenizer and confirmed by Ollama's refusal.
  The extraction fails visibly ("context window full (4104 >= num_ctx 2048)"), with R000 for
  the reviewer. Nothing is cut silently: if a prompt were cut, the untrusted-email rules at
  its start could be lost.
- **Distribution:** Enron prompts have p50 812, p95 1,740 and max 4,092 tokens before
  wrapping. One more email (enron-027) fits the window but leaves less room than budgeted
  for the answer. tasksource: max 1,401, none over budget. Source:
  `evaluation/reports/external-token-budget.md`.
- **Answer size:** an answer adds a few hundred tokens on top of the prompt.

### Option A: keep the latest message, strip quoted history

Before wrapping, remove quoted reply history: lines starting with `>`, and the blocks after
"-----Original Message-----", "On … wrote:" or "From: … Sent: …" (the same in FR/DE/IT).
**Forwarded messages are kept**: in a forward from an agent ("Fwd:", ood-001), the request is
in the forwarded part. Quotes are still checked against the **full** email. The R009 safety
net also still scans the full email, so a health word left in the stripped history still
blocks for the reviewer.

| Impact | |
|---|---|
| Cassettes | Every email with quoted history gets a new prompt, so its cassette entry no longer matches. Re-recording is needed for those emails, under a new prompt version (the model's input changes). Emails without history keep their entries. |
| VRAM / RAM | None: `num_ctx` stays 2048. |
| Latency | Lower on long threads (shorter prompts); unchanged elsewhere. |
| Risk | Information that exists only in the history: the dates of the booking quoted under "yes, please confirm", or an allergy mentioned earlier in the thread. R009 (full-email scan) covers health words; booking values from the history would be missing, and R003/R016 would flag them. |
| Unknown | How many emails would shrink below the window. It can be measured offline with the tokenizer, before any model run (no heavy step). |

### Option B: retry a too-long prompt with `num_ctx` 4096

| Impact | |
|---|---|
| Fit | **Not enough for enron-032**: its 4,104-token prompt plus the answer needs about 5,120 tokens, so the retry would fail as well. A 6,144-token retry would fit this email but not a longer one. |
| Cassettes | `num_ctx` is not part of the cassette key. A retry under the same key would replay the wrong answer, so the key must gain `num_ctx` when it is not the default. Existing entries stay valid. |
| VRAM / RAM | A context change makes Ollama reload the model, twice per long email: up, then back to 2048. The KV cache grows with the context. qwen3 4B is already only 66–72 % on the GPU at 2048, so more of it moves to the CPU during the retry. |
| Latency | Two reloads (seconds each) plus a long prompt evaluated mostly on CPU: expect well over a minute for such an email, against p50 18.5 s on Enron. |
| Risk | No information is lost. The memory guard and the reload logic must handle a mid-run reload. |

### Recommendation

**Option A**, measured first. Rerun the token count with history stripped on dev, OOD and
the 110 external emails. Then decide on the numbers. Keep the visible failure (no retry) for
an email that still does not fit: at about 1 in 50 real emails, the reviewer reads it in
full. Option B costs reloads and VRAM on a 4 GB card, and at 4096 it would not have saved
the one real case.

## 2. Complaints filed as bookings (candidate for schema v6)

On the 60 real tasksource hotel emails (complaints, billing, service requests; no booking by
construction), qwen3 gave **9 false bookings**:

| Category given | Emails |
|---|---|
| modification | 7 |
| cancellation | 1 |
| new_booking | 1 |

The list with ids is in `evaluation/reports/external-negatives.md`. A complaint about a stay
has no category of its own in schema v5, so the model falls back on the nearest booking
category.

**Candidate for a future schema v6:** add a `complaint` category, routed to the camp manager
with no booking action. It would change the prompt, the schema and every cassette (a full
re-run), so it should wait for a schema version that is needed for other reasons as well.
Until then, checked on the re-score: none of the 9 cites a recognised dossier, so all 9 get
R022 and none is actionable:
- R016 (inquiry) holds the cancellation and the 3 date changes;
- R007 (match by hand) flags the 4 modifications without dates;
- R003 and R005 flag the new booking.

Every request still goes to human review.
