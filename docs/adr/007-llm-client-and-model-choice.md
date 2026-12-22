# ADR 007: Provider-agnostic LLM client; model chosen by benchmark

**Status:** Accepted (phase 1), implemented in phase 2

## Context

Only a local model is allowed (Ollama, 4 GB VRAM GTX 1650 Ti, CPU fallback). `qwen2.5:3b`
from the initial brief is outdated.

## Decision

A `LLMClient` protocol with `OllamaClient`, `FakeLLMClient` (deterministic) and
`RecordedLLMClient` (replays recorded responses in CI). No model is hard-coded:
`tasks bench-llm` compares **qwen3:4b-instruct-2507, gemma4:e4b and phi4-mini** (Q4) on the dev
set (field accuracy, allergy recall, latency, VRAM), **thinking mode disabled**; the winner
becomes the default `OLLAMA_MODEL` and the table is published in `evaluation/reports/`.
Until then `.env.example` carries a provisional value.

## Implementation (phase 2)

`holidayops_core.extraction.llm`: `OllamaClient` calls the native `/api/chat` with
`format` = the Pydantic JSON schema, `think: false` (retried without the flag for models that
reject it), `temperature 0`, fixed seed, `num_ctx 2048` (measured need about 1,400 tokens at most; 4096 wasted VRAM on KV cache, see the amendment below). `RecordedLLMClient` stores answers in
a JSONL cassette keyed by `sha256(model, system, prompt, schema)`, so CI replays real model
output without a GPU. `OllamaClient.loaded_models()` reads `/api/ps` (VRAM footprint) for the
benchmark.

### Cassette integrity

A recorded answer is keyed by `sha256(cassette format, model, model digest, prompt version,
system prompt, wrapped prompt, output schema)`. Any change (re-pulled weights, prompt edit,
injection wrapper, schema) makes it a miss: answered live when Ollama is available, refused
offline. `evaluation/cassettes/models.json` records the digest each cassette was made with,
so CI replays offline; when a live run sees a new digest the old cassette moves to
`evaluation/cassettes/archive/` (git-ignored). Entries of an older key format are ignored.

### Benchmark candidates: download sizes (Ollama registry manifests, 2026-12-21)

| Tag | Download | Weights | Notes |
|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 2.50 GB | 2.50 GB | text only, non-thinking variant |
| `phi4-mini:3.8b-q4_K_M` (= `latest`) | 2.49 GB | 2.49 GB | text only |
| `gemma4:e4b` (= `e4b-it-q4_K_M`) | 6.58 GB | 5.49 GB + 0.99 GB vision projector | weights exceed 4 GB VRAM: partial CPU offload |
| `gemma4:e2b` (chosen instead of e4b) | 4.59 GB | 3.50 GB + 0.99 GB projector | closer to the VRAM budget |

### Phase 2 review decisions

- `gemma4:e4b` is **dropped**: its 5.49 GB of weights do not fit in 4 GB of VRAM, so it would
  run partly on CPU and skew the latency comparison. `gemma4:e2b` replaces it, keeping three
  model families (Qwen, Phi, Gemma). Benchmark tags: `qwen3:4b-instruct-2507-q4_K_M`,
  `phi4-mini:3.8b-q4_K_M`, `gemma4:e2b-it-q4_K_M` (about 9.6 GB in total).
- Splits: **dev** (benchmark, prompt work), **validation** (confidence calibration only),
  **test** (final score only), plus a hand-written **out-of-distribution** set scored apart.
- **Selection rule, fixed before any run**: disqualify models failing on more than 5 % of
  emails; keep those within 5 points of the best health recall; highest field accuracy wins,
  within 1 point the lower p50 latency wins (`evaluation.metrics.pick_winner`).
- Runs use the native Windows Ollama (ADR 018), one model loaded at a time, and stop when host
  memory crosses the safety limits.

## Consequences

+ Swappable provider; CI never needs a GPU.
- Benchmark numbers are specific to this synthetic dataset and this GPU.

## Amendment 2026-12-22: schema v4 and context size

- **Quote only for given values (prompt `.4`): rejected.** An `anyOf` with an "absent" branch
  needing no quote let the model declare every field absent (accuracy 38.8 %, log #31).
  Prompt `.5` keeps the `.3` shape (both keys required, nullable), puts `quote` before
  `value`, and enforces "no value without a quote" in validation: re-asked once, then R000.
- **Shorter output.** Quotes of 15 words at most and compact single-line JSON (baseline-v3
  answers carried about 180 characters of indentation each).
- **`num_ctx` 2048.** baseline-v3 used 515-624 prompt and 214-337 answer tokens; the longest
  email adds about 60 tokens. The KV cache of 4096 pushed a third of qwen3 onto the CPU. If
  prompt + answer reach `num_ctx`, `OllamaClient` raises instead of returning an answer that
  may come from a prompt Ollama truncated silently (losing the untrusted-email rules).
- **Health post-filter** after grounding (see `evaluation/README.md`), not a prompt change.

Prompt version `2026-12-22.6`: the instructions and schema of `.5`, retargeted to the
holiday-resort operator in Australia (project rename). The three models are compared on one
version only, so qwen3's `.5` results (old safari prompt) do not carry over and qwen3 is
re-run on `.6`. A fingerprint of the prompt is registered with its label. A unit test and
the live benchmark refuse a prompt that changed without a new label.

## Outcome 2026-12-22: default model

Run under the frozen prompt `2026-12-22.6` and applied by the fixed rule above
(`evaluation/reports/prompt-v6/final-benchmark.md`):

| Model | Dev fields | Dev health recall | Failures | Result |
|---|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 96.9 % [95.4, 98.3] | 100 % | 0 % | **selected** |
| `phi4-mini:3.8b-q4_K_M` | 80.8 % [78.1, 83.1] | 100 % | 0 % | lower field accuracy (category always null) |
| `gemma4:e2b` | 91.2 % on a 10-email smoke | 100 % | 0 % | smoke only: more than 5 points below qwen3 on the same 10 emails (97.5 %) |

`OLLAMA_MODEL` in `.env.example` is now the exact benchmarked tag
`qwen3:4b-instruct-2507-q4_K_M`. The model card is [docs/model-card.md](../model-card.md).
The test split stays unscored until the owner asks for the final score.
