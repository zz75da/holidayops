"""The LLMClient interface and its implementations (ADR 007).

Everything that talks to a model goes through :class:`LLMClient`:

- :class:`OllamaClient`   - local Ollama, JSON-schema constrained output, thinking disabled;
- :class:`FakeLLMClient`  - scripted answers for unit tests;
- :class:`RecordedLLMClient` - replays a JSONL "cassette" of real answers (CI, offline demo),
  or records one while wrapping a real client.
"""

import hashlib
import json
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx


class LLMError(RuntimeError):
    """The model could not be reached or returned an unusable answer."""


@dataclass(frozen=True)
class LLMRequest:
    system: str
    prompt: str  # includes the untrusted-data wrapper around the email
    schema: dict[str, Any]
    version: str = ""  # prompt version (extractor.PROMPT_VERSION)


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMClient(Protocol):
    @property
    def model(self) -> str: ...

    def complete_json(self, request: LLMRequest) -> LLMResponse:
        """Return a JSON document that should match ``request.schema``."""
        ...


# Bump when the key layout changes: every older cassette entry then becomes a miss.
CASSETTE_FORMAT = "2"
# Ollama's HTTP 400 for a prompt longer than num_ctx, e.g. "request (4104 tokens) exceeds the
# available context size (2048 tokens), try increasing it".
_CONTEXT_REJECTED = re.compile(r"request \((\d+) tokens\) exceeds the available context size")


def request_key(model: str, request: LLMRequest, digest: str | None = None) -> str:
    """Cassette key. An answer is replayed only for the *same* model weights (digest), prompt
    version, system prompt, wrapped prompt and output schema; anything else is a miss."""
    blob = json.dumps(
        [
            CASSETTE_FORMAT,
            model,
            digest,
            request.version,
            request.system,
            request.prompt,
            request.schema,
        ],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class FakeLLMClient:
    """Answers from a list (one per call) or from a function of the request."""

    def __init__(
        self,
        answers: Iterable[str] | Callable[[LLMRequest], str],
        *,
        model: str = "fake",
    ) -> None:
        self._model = model
        self._fn = answers if callable(answers) else None
        self._queue = [] if callable(answers) else list(answers)
        self.requests: list[LLMRequest] = []

    @property
    def model(self) -> str:
        return self._model

    def complete_json(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if self._fn is not None:
            content = self._fn(request)
        elif self._queue:
            content = self._queue.pop(0)
        else:
            raise LLMError("FakeLLMClient has no answer left")
        return LLMResponse(content=content, model=self._model, latency_ms=0)


class RecordedLLMClient:
    """Replay (default) or record model answers in a JSONL cassette.

    ``digest`` identifies the model weights (Ollama manifest digest). Entries recorded with
    another digest, prompt version, prompt, schema or cassette format never match: they are
    misses, answered live when ``record_with`` is given, refused otherwise.
    """

    def __init__(
        self,
        cassette: Path,
        *,
        model: str,
        digest: str | None = None,
        record_with: LLMClient | None = None,
    ):
        self._path = cassette
        self._model = record_with.model if record_with else model
        self._digest = digest
        self._inner = record_with
        self._answers: dict[str, dict[str, Any]] = {}
        if cassette.exists():
            for line in cassette.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    if entry.get("format") == CASSETTE_FORMAT:  # older layouts: never replayed
                        self._answers[entry["key"]] = entry

    @property
    def model(self) -> str:
        return self._model

    def has(self, request: LLMRequest) -> bool:
        return request_key(self._model, request, self._digest) in self._answers

    def complete_json(self, request: LLMRequest) -> LLMResponse:
        key = request_key(self._model, request, self._digest)
        entry = self._answers.get(key)
        if entry is not None:
            return LLMResponse(
                content=entry["content"],
                model=self._model,
                latency_ms=int(entry.get("latency_ms", 0)),
                prompt_tokens=entry.get("prompt_tokens"),
                completion_tokens=entry.get("completion_tokens"),
            )
        if self._inner is None:
            raise LLMError(f"no recorded answer for this request (model {self._model})")
        response = self._inner.complete_json(request)
        entry = {
            "format": CASSETTE_FORMAT,
            "key": key,
            "model": response.model,
            "digest": self._digest,
            "prompt_version": request.version,
            "content": response.content,
            "latency_ms": response.latency_ms,
            "prompt_tokens": response.prompt_tokens,
            "completion_tokens": response.completion_tokens,
        }
        self._answers[key] = entry
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return response


@dataclass(frozen=True)
class OllamaOptions:
    temperature: float = 0.0
    seed: int = 42
    # Measured need: prompts of 515-624 tokens, answers of 214-337 (longest email ~700 prompt
    # tokens). 4096 wasted VRAM on KV cache and pushed a third of the model onto the CPU.
    num_ctx: int = 2048
    keep_alive: str = "2m"  # matches OLLAMA_KEEP_ALIVE on the host
    timeout_s: float = 180.0


class OllamaClient:
    """Local Ollama through its native /api/chat endpoint.

    Uses Ollama structured outputs (``format`` = JSON schema) so small models emit valid JSON,
    and ``think: false`` so reasoning models answer directly. Models that do not support the
    ``think`` flag are retried once without it.
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://localhost:11434",
        options: OllamaOptions | None = None,
        http: httpx.Client | None = None,
    ) -> None:
        self._model = model
        self._options = options or OllamaOptions()
        self._http = http or httpx.Client(base_url=base_url, timeout=self._options.timeout_s)

    @property
    def model(self) -> str:
        return self._model

    def _payload(self, request: LLMRequest, *, think: bool | None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "format": request.schema,
            "stream": False,
            "keep_alive": self._options.keep_alive,
            "options": {
                "temperature": self._options.temperature,
                "seed": self._options.seed,
                "num_ctx": self._options.num_ctx,
            },
        }
        if think is not None:
            payload["think"] = think
        return payload

    def complete_json(self, request: LLMRequest) -> LLMResponse:
        started = time.perf_counter()
        response = self._post(self._payload(request, think=False))
        if response.status_code == 400 and "think" in response.text.lower():
            response = self._post(self._payload(request, think=None))
        too_long = _CONTEXT_REJECTED.search(response.text) if response.status_code == 400 else None
        if too_long:
            # Recent Ollama versions refuse an over-long prompt instead of truncating it: same
            # outcome for the pipeline, so the same error label (the benchmark counts it).
            raise LLMError(
                f"context window full ({too_long.group(1)} >= num_ctx {self._options.num_ctx}): "
                "request refused by Ollama"
            )
        if response.status_code != 200:
            raise LLMError(f"Ollama returned HTTP {response.status_code}: {response.text[:200]}")
        try:
            body = response.json()
            content = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError("unexpected Ollama response shape") from exc
        prompt_tokens = body.get("prompt_eval_count")
        completion_tokens = body.get("eval_count")
        used = (prompt_tokens or 0) + (completion_tokens or 0)
        if used >= self._options.num_ctx:
            # Ollama silently drops the start of an over-long prompt: the system instructions
            # (including the untrusted-email rules) may be gone. Never trust such an answer.
            raise LLMError(
                f"context window full ({used} >= num_ctx {self._options.num_ctx}): "
                "answer may come from a truncated prompt"
            )
        return LLMResponse(
            content=content,
            model=self._model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        try:
            return self._http.post("/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"cannot reach Ollama: {exc.__class__.__name__}") from exc

    def _keep_alive(self, keep_alive: str | int) -> None:
        # Same num_ctx as the requests: otherwise Ollama loads with its default context, and the
        # first request reloads the model (wrong VRAM reading, load time counted as latency).
        payload = {
            "model": self._model,
            "keep_alive": keep_alive,
            "options": {"num_ctx": self._options.num_ctx},
        }
        try:
            response = self._http.post("/api/generate", json=payload)
        except httpx.HTTPError as exc:
            raise LLMError(f"cannot reach Ollama: {exc.__class__.__name__}") from exc
        if response.status_code != 200:
            raise LLMError(f"Ollama returned HTTP {response.status_code}: {response.text[:200]}")

    def load(self) -> None:
        """Load the model without generating (keeps the load time out of latency figures)."""
        self._keep_alive(self._options.keep_alive)

    def unload(self) -> None:
        """Free the model's RAM/VRAM now (``keep_alive: 0``)."""
        self._keep_alive(0)

    def digest(self) -> str:
        """Manifest digest of the local model (GET /api/tags); identifies the exact weights."""
        try:
            response = self._http.get("/api/tags")
            response.raise_for_status()
            models = response.json().get("models", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError("cannot read Ollama /api/tags") from exc
        for entry in models:
            if isinstance(entry, dict) and self._model in (entry.get("name"), entry.get("model")):
                return str(entry["digest"])
        raise LLMError(f"model {self._model} is not pulled in Ollama")

    def loaded_models(self) -> list[dict[str, Any]]:
        """Models currently in memory with their VRAM footprint (GET /api/ps)."""
        try:
            response = self._http.get("/api/ps")
            response.raise_for_status()
            models = response.json().get("models", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError("cannot read Ollama /api/ps") from exc
        return [m for m in models if isinstance(m, dict)]
