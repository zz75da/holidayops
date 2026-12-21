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

## Consequences

+ Swappable provider; CI never needs a GPU.
- Benchmark numbers are specific to this synthetic dataset and this GPU.
