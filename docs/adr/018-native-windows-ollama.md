# ADR 018: Native Windows Ollama instead of the Docker container

**Status:** Accepted (phase 2)

## Context

The development machine has 16 GB of RAM and a 4 GB GTX 1650 Ti. During phase 2 the host ran
out of commit memory: the Docker Desktop VM (then capped at 9.7 GB), Chrome, the IDE and the
test suite together exhausted it. An Ollama container would have added its CUDA image (several
GB on disk) and its model files inside the Docker WSL2 virtual disk, which grows but never
shrinks by itself.

## Decision

- The LLM runs in the **native Windows Ollama** (already installed). Local tools (`uv run`)
  use `OLLAMA_BASE_URL=http://localhost:11434`; containers use
  `http://host.docker.internal:11434`.
- The Docker `ollama` service stays as an **optional fallback** for machines without native
  Ollama, in its own `ollama-docker` profile so `up ai` never starts it.
- Host settings (Windows user environment): `OLLAMA_MAX_LOADED_MODELS=1`,
  `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=2m`. The client sends `keep_alive: 2m` too and
  the benchmark unloads each model (`keep_alive: 0`) before loading the next.
- The Docker VM is capped at 6.2 GB in `.wslconfig`.
- Heavy steps (model download, benchmark, image builds, the full integration suite) are run
  with Chrome closed, after a `tasks mem` reading, and stop below 2 GB free RAM or above 80 %
  of the commit limit (`tasks.ps1 mem`, `holidayops_core.evaluation.memguard`).

## Consequences

+ Direct GPU access without the NVIDIA container toolkit; one less multi-GB image.
+ Models live in `%USERPROFILE%\.ollama\models`: `ollama rm` frees the disk immediately, no
  virtual-disk compaction needed.
+ A smaller Docker VM leaves memory to Windows, the IDE and the browser.
- Setup differs between Windows (native) and CI/Linux (no LLM: cassettes are replayed).
- The Ollama version on the host is not pinned by Compose; the benchmark report records it.
