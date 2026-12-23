"""Benchmark scoring, winner rule, memory guard and CLI (offline: cassettes, no Ollama)."""

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from holidayops_core.evaluation import bench, memguard
from holidayops_core.evaluation.__main__ import main
from holidayops_core.evaluation.memguard import MemoryLimitError, MemorySnapshot
from holidayops_core.evaluation.metrics import (
    Summary,
    calibration,
    pick_winner,
    score_email,
    summarise,
    values_match,
)
from holidayops_core.extraction.canonical import canonical_email_text
from holidayops_core.extraction.extractor import Extractor, wrap_email
from holidayops_core.extraction.llm import (
    FakeLLMClient,
    LLMRequest,
    LLMResponse,
    RecordedLLMClient,
)
from holidayops_core.synthetic import emails as email_data
from holidayops_core.synthetic import fixtures, ood

DEV = [e for e in fixtures.generated() if e.split == "dev"][:8]
VALIDATION = [e for e in fixtures.generated() if e.split == "validation"][:4]
OK = MemorySnapshot(free_ram_gb=8, total_ram_gb=16, commit_used_gb=10, commit_limit_gb=46)


def _oracle(gold: email_data.GoldEmail, *, drop_health: bool = False) -> str:
    answer: dict[str, Any] = dict(gold.fields)
    answer["health"] = [] if drop_health else gold.health
    return json.dumps(answer, ensure_ascii=False)


def _record(
    cassettes: Path, model: str, emails: list[email_data.GoldEmail], answer: Callable[..., str]
) -> None:
    """Record one cassette answer per email, as a real run would."""
    by_prompt = {wrap_email(canonical_email_text(g.subject, g.body)): g for g in emails}

    def respond(request: LLMRequest) -> str:
        return answer(by_prompt[request.prompt])

    client = RecordedLLMClient(
        cassettes / f"{bench.slug(model)}.jsonl",
        model=model,
        record_with=FakeLLMClient(respond, model=model),
    )
    extractor = Extractor(client, bench.CAMP_REFS)
    for gold in emails:
        extractor.run(bench.email_text(gold))


# ------------------------------------------------------------------ metrics
@pytest.mark.parametrize(
    ("name", "predicted", "gold", "ok"),
    [
        ("client_name", "emily carter", "Emily Carter", True),
        ("client_name", "Elodie Lefevre", "Élodie Lefèvre", True),
        ("client_name", "Dubois", "Mr and Mrs Dubois", True),
        ("client_name", "Emily", "Emily Carter", True),
        ("client_name", "Emily Stone", "Emily Carter", False),
        ("camp_code", "kop", "KOP", True),
        ("adults", 2, 2, True),
        ("adults", 3, 2, False),
        ("children", None, None, True),
        ("children", 0, None, False),
    ],
)
def test_values_match(name: str, predicted: Any, gold: Any, ok: bool) -> None:
    assert values_match(name, predicted, gold) is ok


def test_perfect_answers_score_100_percent() -> None:
    scores = []
    for gold in DEV:
        outcome = Extractor(FakeLLMClient([_oracle(gold)]), bench.CAMP_REFS).run(
            bench.email_text(gold)
        )
        scores.append(score_email(gold, outcome))
    summary = summarise(scores)
    assert summary.field_accuracy == 1.0
    assert summary.failure_rate == 0.0
    assert summary.invalid_json_rate == 0.0
    assert summary.health_false_positives == 0
    if any(s.health_gold for s in scores):
        assert summary.health_recall == 1.0
    assert summary.grounding.get("none", 0) == 0


def test_missed_health_and_failures_are_counted() -> None:
    gold = next(e for e in fixtures.generated() if e.health)
    missed = Extractor(FakeLLMClient([_oracle(gold, drop_health=True)]), bench.CAMP_REFS).run(
        bench.email_text(gold)
    )
    failed = Extractor(FakeLLMClient(["nope", "nope"]), bench.CAMP_REFS).run(bench.email_text(gold))
    summary = summarise([score_email(gold, missed), score_email(gold, failed)])
    assert summary.health_recall == 0.0
    assert summary.failure_rate == 0.5
    assert summary.invalid_json_rate == 0.5


def test_health_false_positive_is_counted() -> None:
    first = next(e for e in fixtures.generated() if not e.health)
    # A grounded sentence with a health term that is not a gold health item.
    gold = dataclasses.replace(first, body=first.body + "\nWe love the gluten-free bakery nearby.")
    answer = json.loads(_oracle(gold))
    answer["health"] = [
        {
            "kind": "allergy",
            "label": "x",
            "severity": "mild",
            "traveller": None,
            "quote": "the gluten-free bakery",
        },
        {
            "kind": "allergy",
            "label": "z",
            "severity": "mild",
            "traveller": None,
            "quote": "Subject",  # in the email, no health term: set aside (log #52)
        },
        {
            "kind": "allergy",
            "label": "y",
            "severity": "mild",
            "traveller": None,
            "quote": "not in the email at all",
        },
    ]
    outcome = Extractor(FakeLLMClient([json.dumps(answer)]), bench.CAMP_REFS).run(
        bench.email_text(gold)
    )
    summary = summarise([score_email(gold, outcome)])
    # The grounded but wrong item is a false positive; the one whose quote is not in the
    # email and the one without a health term are set aside by the health filter (counted
    # apart, not lost from review).
    assert summary.health_false_positives == 1
    assert summary.health_fp_emails == 1.0
    assert (summary.health_discarded, summary.health_discarded_gold) == (2, 0)


def test_calibration_buckets() -> None:
    gold = DEV[0]
    answer = json.loads(_oracle(gold))
    answer["client_name"] = {"value": "Someone Else", "quote": "invented"}
    outcome = Extractor(FakeLLMClient([json.dumps(answer)]), bench.CAMP_REFS).run(
        bench.email_text(gold)
    )
    rows = {r["bucket"]: r for r in calibration([score_email(gold, outcome)])}
    assert rows["0-0.49 (not grounded / invalid)"]["fields"] == 1
    assert rows["0-0.49 (not grounded / invalid)"]["accuracy"] == 0.0
    assert rows["1.0 (exact/normalized, consistent)"]["accuracy"] == 1.0


def _summary(**kw: Any) -> Summary:
    base: dict[str, Any] = {
        "emails": 10, "field_accuracy": 0.9, "per_field": {}, "health_recall": 0.9,
        "allergy_recall": 0.9, "health_false_positives": 0, "health_fp_emails": 0.0,
        "grounding": {}, "invalid_json_rate": 0.0, "failure_rate": 0.0,
        "latency_p50_ms": 1000, "latency_p95_ms": 2000,
    }  # fmt: skip
    base.update(kw)
    return Summary(**base)


def test_winner_rule() -> None:
    # Best accuracy but recall 10 points below the best: excluded by the health rule.
    assert pick_winner({
        "a": _summary(field_accuracy=0.95, health_recall=0.80),
        "b": _summary(field_accuracy=0.90, health_recall=0.90),
    }) == "b"  # fmt: skip
    # Within 1 point of accuracy: the faster model wins.
    assert pick_winner({
        "slow": _summary(field_accuracy=0.905, latency_p50_ms=5000),
        "fast": _summary(field_accuracy=0.900, latency_p50_ms=2000),
    }) == "fast"  # fmt: skip
    # Too many failures: disqualified.
    assert pick_winner({"x": _summary(failure_rate=0.2)}) is None


# ------------------------------------------------------------------ memory guard
def test_memory_snapshot_limits() -> None:
    assert OK.problems() == []
    low = MemorySnapshot(free_ram_gb=1.5, total_ram_gb=16, commit_used_gb=40, commit_limit_gb=46)
    assert len(low.problems()) == 2
    assert "commit" in low.text()
    with pytest.raises(MemoryLimitError):
        memguard.check(low)
    memguard.check(None)
    memguard.check(OK)


def test_live_snapshot_shape() -> None:
    reading = memguard.snapshot()
    if reading is not None:  # Windows only
        assert reading.total_ram_gb > 0
        assert 0 <= reading.commit_share <= 1


# ------------------------------------------------------------------ runs and CLI
def test_run_model_replays_a_cassette_offline(tmp_path: Path) -> None:
    _record(tmp_path, "m1", DEV, _oracle)
    run = bench.run_model("m1", {"dev": DEV}, cassettes=tmp_path, base_url=None)
    assert run.summaries["dev"].field_accuracy == 1.0
    assert run.memory is None  # replay: no live memory readings
    assert run.vram is None


def test_live_run_stops_on_memory_limit_and_unloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    class FakeOllama:
        def __init__(self, model: str, base_url: str | None = None) -> None:
            self.model = model

        def load(self) -> None:
            calls.append("load")

        def unload(self) -> None:
            calls.append("unload")

        def digest(self) -> str:
            return "sha256:aaa"

        def loaded_models(self) -> list[dict[str, Any]]:
            return [{"name": self.model, "size": 4e9, "size_vram": 3e9}]

    monkeypatch.setattr(bench, "OllamaClient", FakeOllama)
    # Nothing recorded: the run is live; memory drops right after the model is loaded.
    readings = iter([OK, MemorySnapshot(0.5, 16, 10, 46)])
    progress: list[str] = []
    with pytest.raises(MemoryLimitError):
        bench.run_model(
            "m1",
            {"dev": DEV[:1]},
            cassettes=tmp_path,
            base_url="http://ollama.test",
            memory=lambda: next(readings),
            progress=progress.append,
        )
    assert calls == ["load", "unload"]  # unloaded even when the run stops
    assert any("memory before" in line for line in progress)


def test_vram_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    class Loaded:
        def __init__(self, model: str, base_url: str | None = None) -> None:
            pass

        def loaded_models(self) -> list[dict[str, Any]]:
            return [{"name": "m1", "size": 4_000_000_000, "size_vram": 3_000_000_000}]

    monkeypatch.setattr(bench, "OllamaClient", Loaded)
    assert bench._vram("m1", "http://x") == {"size_gb": 4.0, "vram_gb": 3.0, "gpu_share": 0.75}
    assert bench._vram("other", "http://x") is None
    assert bench._vram("m1", None) is None


def test_cli_bench_and_validate_offline(tmp_path: Path) -> None:
    dev = [e for e in fixtures.generated() if e.split == "dev"][:3]
    ood_emails = ood.load()[:2]
    for model in ("m-a", "m-b"):
        _record(tmp_path / "c", model, dev + ood_emails, _oracle)
    _record(tmp_path / "c", "m-a", VALIDATION[:3], _oracle)
    common = ["--offline", "--cassettes", str(tmp_path / "c"), "--reports", str(tmp_path / "r")]

    code = main([*common, "bench", "--models", "m-a,m-b", "--splits", "dev", "--limit", "3"])
    assert code == 0
    report = (tmp_path / "r" / "bench-llm-dev-smoke3.md").read_text(encoding="utf-8")
    assert "Winner: `m-a`" in report  # tie on everything: alphabetical
    data = json.loads((tmp_path / "r" / "bench-llm-dev-smoke3.json").read_text(encoding="utf-8"))
    assert data["winner"] == "m-a"

    assert main([*common, "bench", "--models", "m-a", "--splits", "ood", "--limit", "2"]) == 0
    ood_report = (tmp_path / "r" / "bench-llm-ood-smoke2.md").read_text(encoding="utf-8")
    assert "Out-of-distribution" in ood_report


def test_cli_validate_writes_model_sheet(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "evaluation").mkdir()
    _record(tmp_path / "c", "m-a", VALIDATION[:3], _oracle)
    common = ["--offline", "--cassettes", str(tmp_path / "c"), "--reports", str(tmp_path / "r")]
    common += ["--ood", str(Path(__file__).parents[2] / ood.DEFAULT_PATH)]
    assert main([*common, "validate", "--model", "m-a", "--limit", "3"]) == 0
    assert "Confidence calibration" in (tmp_path / "r" / "validation.md").read_text("utf-8")
    sheet = (tmp_path / "evaluation" / "review_sheet_model.csv").read_text("utf-8-sig")
    assert "min confidence 1.00" in sheet


def test_cli_reports_missing_answers_as_model_error(tmp_path: Path) -> None:
    common = ["--offline", "--cassettes", str(tmp_path), "--reports", str(tmp_path / "r")]
    assert main([*common, "bench", "--models", "absent", "--splits", "dev", "--limit", "1"]) == 0
    report = (tmp_path / "r" / "bench-llm-dev-smoke1.md").read_text(encoding="utf-8")
    assert "No model qualified" in report  # every extraction failed: disqualified


# ------------------------------------------------------------------ cassette integrity
class _DigestOllama:
    """Stands in for OllamaClient: a pulled model with a given digest, answering the oracle."""

    digest_value = "sha256:first"
    answers: dict[str, str] = {}
    calls = 0

    def __init__(self, model: str, base_url: str | None = None) -> None:
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def digest(self) -> str:
        return type(self).digest_value

    def complete_json(self, request: LLMRequest) -> Any:
        from holidayops_core.extraction.llm import LLMResponse

        type(self).calls += 1
        return LLMResponse(
            content=type(self).answers[request.prompt], model=self._model, latency_ms=1
        )

    def load(self) -> None: ...

    def unload(self) -> None: ...

    def loaded_models(self) -> list[dict[str, Any]]:
        return []


def test_new_model_digest_archives_the_cassette_and_runs_live(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    emails = DEV[:2]
    _DigestOllama.answers = {
        wrap_email(canonical_email_text(g.subject, g.body)): _oracle(g) for g in emails
    }
    _DigestOllama.calls = 0
    monkeypatch.setattr(bench, "OllamaClient", _DigestOllama)
    live = {"cassettes": tmp_path, "base_url": "http://ollama.test", "memory": lambda: OK}

    bench.run_model("m1", {"dev": emails}, **live)  # type: ignore[arg-type]
    assert _DigestOllama.calls == 2  # recorded
    bench.run_model("m1", {"dev": emails}, **live)  # type: ignore[arg-type]
    assert _DigestOllama.calls == 2  # replayed: same digest
    lock = json.loads((tmp_path / bench.LOCK_FILE).read_text(encoding="utf-8"))
    assert lock == {"m1": "sha256:first"}

    _DigestOllama.digest_value = "sha256:second"  # model re-pulled with other weights
    try:
        bench.run_model("m1", {"dev": emails}, **live)  # type: ignore[arg-type]
    finally:
        _DigestOllama.digest_value = "sha256:first"
    assert _DigestOllama.calls == 4  # old answers never replayed: live again
    assert [p.name for p in (tmp_path / "archive").iterdir()] == ["m1-first.jsonl"]
    lock = json.loads((tmp_path / bench.LOCK_FILE).read_text(encoding="utf-8"))
    assert lock == {"m1": "sha256:second"}


def test_offline_replay_needs_the_recorded_digest(tmp_path: Path) -> None:
    emails = DEV[:2]
    _record(tmp_path, "m1", emails, _oracle)  # recorded without digest (no lock entry)
    (tmp_path / bench.LOCK_FILE).write_text(json.dumps({"m1": "sha256:other"}), "utf-8")
    run = bench.run_model("m1", {"dev": emails}, cassettes=tmp_path, base_url=None)
    assert run.summaries["dev"].failure_rate == 1.0  # nothing replayed under another digest


def _live_fake(calls: list[str], emails: list[email_data.GoldEmail]) -> type:
    """A fake Ollama that answers like the oracle and logs load/unload."""
    by_prompt = {wrap_email(canonical_email_text(g.subject, g.body)): g for g in emails}

    class LiveOllama:
        def __init__(self, model: str, base_url: str | None = None) -> None:
            self.model = model

        def load(self) -> None:
            calls.append("load")

        def unload(self) -> None:
            calls.append("unload")

        def digest(self) -> str:
            return "sha256:aaa"

        def loaded_models(self) -> list[dict[str, Any]]:
            return [{"name": self.model, "size": 4e9, "size_vram": 3e9}]

        def complete_json(self, request: LLMRequest) -> LLMResponse:
            calls.append("ask")
            return LLMResponse(
                content=_oracle(by_prompt[request.prompt]), model=self.model, latency_ms=1
            )

    return LiveOllama


def _keys(cassettes: Path) -> set[str]:
    path = cassettes / f"{bench.slug('m1')}.jsonl"
    return {json.loads(line)["key"] for line in path.read_text(encoding="utf-8").splitlines()}


def test_reload_every_starts_a_fresh_model_process_and_keeps_cassette_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    emails = DEV[:6]
    calls: list[str] = []
    monkeypatch.setattr(bench, "OllamaClient", _live_fake(calls, emails))
    live = {"base_url": "http://ollama.test", "memory": lambda: OK}
    # First email recorded beforehand: replayed later, it must not count towards a reload.
    bench.run_model("m1", {"dev": emails[:1]}, cassettes=tmp_path / "a", **live)
    calls.clear()
    progress: list[str] = []
    run = bench.run_model(
        "m1",
        {"dev": emails},
        cassettes=tmp_path / "a",
        progress=progress.append,
        reload_every=2,
        **live,
    )
    # 5 live emails in blocks of 2: load, 2 asks, reload, 2 asks, reload, 1 ask, unload.
    assert calls == [
        "load", "ask", "ask", "unload", "load", "ask", "ask", "unload", "load", "ask", "unload",
    ]  # fmt: skip
    first_reload = next(line.strip() for line in progress if "memory reload" in line)
    assert first_reload.startswith("memory reload 2")
    assert sum("memory reload" in line for line in progress) == 2
    assert any("replayed" in line for line in progress)
    assert run.summaries["dev"].field_accuracy == 1.0

    # Same requests, same cassette keys, with or without reloads.
    calls.clear()
    bench.run_model("m1", {"dev": emails}, cassettes=tmp_path / "b", reload_every=0, **live)
    assert "unload" in calls and calls.count("load") == 1
    assert _keys(tmp_path / "a") == _keys(tmp_path / "b")


def test_cli_accepts_reload_every(tmp_path: Path) -> None:
    _record(tmp_path / "c", "m-a", DEV[:2], _oracle)
    args = ["--offline", "--cassettes", str(tmp_path / "c"), "--reports", str(tmp_path / "r")]
    bench_args = ["bench", "--models", "m-a", "--splits", "dev", "--limit", "2"]
    assert main([*args, *bench_args, "--reload-every", "5"]) == 0


def test_cli_rejects_unknown_splits_instead_of_running_nothing(tmp_path: Path) -> None:
    args = ["--offline", "--cassettes", str(tmp_path), "--reports", str(tmp_path / "r")]
    with pytest.raises(SystemExit, match="unknown split"):
        main([*args, "bench", "--models", "m-a", "--splits", "dev ood"])


def test_report_states_the_real_context_size(tmp_path: Path) -> None:
    from holidayops_core.extraction.llm import OllamaOptions

    _record(tmp_path / "c", "m-a", DEV[:1], _oracle)
    args = ["--offline", "--cassettes", str(tmp_path / "c"), "--reports", str(tmp_path / "r")]
    assert main([*args, "bench", "--models", "m-a", "--splits", "dev", "--limit", "1"]) == 0
    report = (tmp_path / "r" / "bench-llm-dev-smoke1.md").read_text(encoding="utf-8")
    assert f"`num_ctx` {OllamaOptions().num_ctx}" in report


def test_offline_rebuild_keeps_the_live_hardware_readings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    emails = DEV[:2]
    monkeypatch.setattr(bench, "OllamaClient", _live_fake([], emails))
    live = bench.run_model(
        "m1", {"dev": emails}, cassettes=tmp_path, base_url="http://o.test", memory=lambda: OK
    )
    assert live.vram is not None and live.memory is not None
    replay = bench.run_model("m1", {"dev": emails}, cassettes=tmp_path, base_url=None)
    assert (replay.vram, replay.memory) == (live.vram, live.memory)
    saved = json.loads((tmp_path / bench.HARDWARE_FILE).read_text(encoding="utf-8"))
    assert saved["m1"]["dev"]["live_emails"] == 2
    # Readings of another split set or prompt version are never reused.
    assert bench.run_model("m1", {"ood": []}, cassettes=tmp_path, base_url=None).vram is None
    saved["m1"]["dev"]["prompt_version"] = "old"
    (tmp_path / bench.HARDWARE_FILE).write_text(json.dumps(saved), encoding="utf-8")
    assert bench.run_model("m1", {"dev": emails}, cassettes=tmp_path, base_url=None).vram is None


def test_each_split_set_gets_its_own_report(tmp_path: Path) -> None:
    _record(tmp_path / "c", "m-a", DEV[:1], _oracle)
    args = ["--offline", "--cassettes", str(tmp_path / "c"), "--reports", str(tmp_path / "r")]
    assert main([*args, "bench", "--models", "m-a", "--splits", "dev", "--limit", "1"]) == 0
    assert main([*args, "bench", "--models", "m-a", "--splits", "adversarial"]) == 0
    names = sorted(p.name for p in (tmp_path / "r").glob("*.md"))
    assert names == ["bench-llm-adversarial.md", "bench-llm-dev-smoke1.md"]
