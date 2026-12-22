"""LLMClient implementations: fake, recorded cassette and Ollama (mocked HTTP)."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from holidayops_core.extraction.llm import (
    FakeLLMClient,
    LLMError,
    LLMRequest,
    OllamaClient,
    RecordedLLMClient,
    request_key,
)

REQUEST = LLMRequest(system="sys", prompt="Hello", schema={"type": "object"})


def test_fake_client_answers_in_order_then_fails() -> None:
    client = FakeLLMClient(["{}", '{"a": 1}'], model="m")
    assert client.complete_json(REQUEST).content == "{}"
    assert client.complete_json(REQUEST).content == '{"a": 1}'
    assert client.model == "m"
    assert len(client.requests) == 2
    with pytest.raises(LLMError):
        client.complete_json(REQUEST)


def test_fake_client_accepts_a_function() -> None:
    client = FakeLLMClient(lambda r: json.dumps({"echo": r.prompt}))
    assert json.loads(client.complete_json(REQUEST).content) == {"echo": "Hello"}


def test_request_key_depends_on_model_and_prompt() -> None:
    other = LLMRequest(system="sys", prompt="Hello!", schema={"type": "object"})
    assert request_key("a", REQUEST) == request_key("a", REQUEST)
    assert request_key("a", REQUEST) != request_key("b", REQUEST)
    assert request_key("a", REQUEST) != request_key("a", other)


def test_recorded_client_records_then_replays(tmp_path: Path) -> None:
    cassette = tmp_path / "c" / "cassette.jsonl"
    inner = FakeLLMClient(['{"x": 1}'], model="qwen-test")
    recorder = RecordedLLMClient(cassette, model="ignored", record_with=inner)
    assert recorder.model == "qwen-test"
    assert recorder.complete_json(REQUEST).content == '{"x": 1}'
    assert recorder.complete_json(REQUEST).content == '{"x": 1}'  # second call from memory
    assert len(inner.requests) == 1

    replay = RecordedLLMClient(cassette, model="qwen-test")
    assert replay.complete_json(REQUEST).content == '{"x": 1}'
    with pytest.raises(LLMError, match="no recorded answer"):
        replay.complete_json(LLMRequest(system="sys", prompt="other", schema={}))


def _ollama(handler: Any) -> OllamaClient:
    http = httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler))
    return OllamaClient("qwen3:4b-instruct-2507", http=http)


def test_ollama_sends_schema_and_disables_thinking() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        body = {"message": {"content": '{"ok": true}'}, "prompt_eval_count": 12, "eval_count": 5}
        return httpx.Response(200, json=body)

    response = _ollama(handler).complete_json(REQUEST)
    assert response.content == '{"ok": true}'
    assert (response.prompt_tokens, response.completion_tokens) == (12, 5)
    payload = seen[0]
    assert payload["think"] is False
    assert payload["format"] == {"type": "object"}
    assert payload["stream"] is False
    assert payload["options"]["temperature"] == 0
    assert payload["options"]["num_ctx"] == 2048
    assert [m["role"] for m in payload["messages"]] == ["system", "user"]


def test_ollama_retries_without_think_when_unsupported() -> None:
    calls: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        calls.append(payload)
        if "think" in payload:
            return httpx.Response(400, json={"error": "model does not support thinking"})
        return httpx.Response(200, json={"message": {"content": "{}"}})

    assert _ollama(handler).complete_json(REQUEST).content == "{}"
    assert len(calls) == 2
    assert "think" not in calls[1]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"unexpected": True}),
    ],
)
def test_ollama_errors_become_llm_errors(response: httpx.Response) -> None:
    with pytest.raises(LLMError):
        _ollama(lambda _r: response).complete_json(REQUEST)


def test_ollama_unreachable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMError, match="cannot reach Ollama"):
        _ollama(handler).complete_json(REQUEST)


def test_ollama_loaded_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/ps"
        return httpx.Response(200, json={"models": [{"name": "m", "size_vram": 3}, "junk"]})

    assert _ollama(handler).loaded_models() == [{"name": "m", "size_vram": 3}]
    with pytest.raises(LLMError):
        _ollama(lambda _r: httpx.Response(503)).loaded_models()


def test_ollama_load_and_unload_use_keep_alive() -> None:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True})

    client = _ollama(handler)
    client.load()
    client.unload()
    assert [p["keep_alive"] for p in seen] == ["2m", 0]
    # Loaded with the requests' context size, so the first request does not reload it.
    assert all(p["options"]["num_ctx"] == 2048 for p in seen)
    assert all("prompt" not in p for p in seen)  # load/unload never generates


def test_ollama_unload_errors() -> None:
    with pytest.raises(LLMError, match="HTTP 404"):
        _ollama(lambda _r: httpx.Response(404, text="model not found")).unload()

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMError, match="cannot reach"):
        _ollama(refuse).load()


@pytest.mark.parametrize(
    "change",
    [
        {"digest": "sha256:b"},
        {"version": "2026-12-21.2"},
        {"system": "other system prompt"},
        {"prompt": "<email>\nHello\n</email>"},
        {"schema": {"type": "object", "required": ["x"]}},
    ],
)
def test_cassette_key_covers_digest_version_prompt_and_schema(change: dict[str, Any]) -> None:
    base = LLMRequest(system="sys", prompt="Hello", schema={"type": "object"}, version="v3")
    digest = change.pop("digest", "sha256:a")
    other = LLMRequest(**{**base.__dict__, **change})
    assert request_key("m", base, "sha256:a") != request_key("m", other, digest)


def test_cassette_never_replays_another_digest(tmp_path: Path) -> None:
    cassette = tmp_path / "c.jsonl"
    recorder = RecordedLLMClient(
        cassette, model="m", digest="sha256:a", record_with=FakeLLMClient(['{"x": 1}'], model="m")
    )
    recorder.complete_json(REQUEST)
    assert RecordedLLMClient(cassette, model="m", digest="sha256:a").has(REQUEST)
    other = RecordedLLMClient(cassette, model="m", digest="sha256:b")
    assert not other.has(REQUEST)
    with pytest.raises(LLMError, match="no recorded answer"):
        other.complete_json(REQUEST)


def test_entries_of_an_older_cassette_format_are_ignored(tmp_path: Path) -> None:
    cassette = tmp_path / "old.jsonl"
    legacy = {"key": request_key("m", REQUEST, None), "content": "{}", "latency_ms": 1}
    cassette.write_text(json.dumps(legacy) + "\n", encoding="utf-8")  # no "format": v1
    assert not RecordedLLMClient(cassette, model="m").has(REQUEST)


def test_ollama_digest() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        models = [{"name": "qwen3:4b-instruct-2507", "digest": "abc"}, {"name": "other"}]
        return httpx.Response(200, json={"models": models})

    assert _ollama(handler).digest() == "abc"
    absent = OllamaClient(
        "absent",
        http=httpx.Client(base_url="http://o.test", transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(LLMError, match="not pulled"):
        absent.digest()
    with pytest.raises(LLMError, match="api/tags"):
        _ollama(lambda _r: httpx.Response(500)).digest()


def test_full_context_window_is_an_error_not_an_answer() -> None:
    # Ollama drops the start of an over-long prompt silently: the system rules may be gone.
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"message": {"content": "{}"}, "prompt_eval_count": 1900, "eval_count": 148}
        return httpx.Response(200, json=body)

    with pytest.raises(LLMError, match="context window full"):
        _ollama(handler).complete_json(REQUEST)


def test_prompt_refused_as_too_long_is_a_context_window_error() -> None:
    # Newer Ollama refuses an over-long prompt with HTTP 400 (seen live on enron-032).
    error = (
        '{"error":"request (4104 tokens) exceeds the available context size (2048 tokens), '
        'try increasing it"}'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text=error)

    with pytest.raises(LLMError, match=r"context window full \(4104 >= num_ctx \d+\)"):
        _ollama(handler).complete_json(REQUEST)
