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

`safariops_core.extraction.llm`: `OllamaClient` calls the native `/api/chat` with
`format` = the Pydantic JSON schema, `think: false` (retried without the flag for models that
reject it), `temperature 0`, fixed seed, `num_ctx 4096`. `RecordedLLMClient` stores answers in
a JSONL cassette keyed by `sha256(model, system, prompt, schema)`, so CI replays real model
output without a GPU. `OllamaClient.loaded_models()` reads `/api/ps` (VRAM footprint) for the
benchmark.

### Benchmark candidates: download sizes (Ollama registry manifests, 2026-12-21)

| Tag | Download | Weights | Notes |
|---|---|---|---|
| `qwen3:4b-instruct-2507-q4_K_M` | 2.50 GB | 2.50 GB | text only, non-thinking variant |
| `phi4-mini:3.8b-q4_K_M` (= `latest`) | 2.49 GB | 2.49 GB | text only |
| `gemma4:e4b` (= `e4b-it-q4_K_M`) | 6.58 GB | 5.49 GB + 0.99 GB vision projector | weights exceed 4 GB VRAM: partial CPU offload |
| `gemma4:e2b` (alternative) | 4.59 GB | 3.50 GB + 0.99 GB projector | closer to the VRAM budget |

## Consequences

+ Swappable provider; CI never needs a GPU.
- Benchmark numbers are specific to this synthetic dataset and this GPU.
