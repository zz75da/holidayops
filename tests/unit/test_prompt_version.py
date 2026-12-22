"""The prompt label must follow the prompt: no answer is recorded under a stale version."""

import json
from pathlib import Path
from typing import Any

import pytest

from holidayops_core.evaluation import bench
from holidayops_core.extraction import extractor
from holidayops_core.extraction.extractor import (
    PROMPT_FINGERPRINT,
    PROMPT_VERSION,
    RETIRED_PROMPT_VERSIONS,
    CampRef,
    StalePromptVersionError,
    check_prompt_version,
    prompt_fingerprint,
)
from holidayops_core.synthetic import emails as email_data

CASSETTES = Path("evaluation/cassettes")


def test_fingerprint_matches_the_current_prompt() -> None:
    # If this fails, the prompt, the camp names or the schema changed: bump PROMPT_VERSION,
    # retire the old label and register the new fingerprint (never reuse a label).
    assert prompt_fingerprint(bench.CAMP_REFS) == PROMPT_FINGERPRINT
    check_prompt_version(bench.CAMP_REFS)


def test_current_label_is_new_and_old_ones_are_retired() -> None:
    assert PROMPT_VERSION == "2026-12-22.6"
    assert PROMPT_VERSION not in RETIRED_PROMPT_VERSIONS
    assert "2026-12-22.5" in RETIRED_PROMPT_VERSIONS  # last safari-domain prompt


def test_committed_cassettes_hold_only_retired_or_current_labels() -> None:
    known = RETIRED_PROMPT_VERSIONS | {PROMPT_VERSION}
    for path in CASSETTES.glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            assert json.loads(line)["prompt_version"] in known, path


def test_a_changed_prompt_is_refused() -> None:
    renamed = (*bench.CAMP_REFS[:-1], CampRef(bench.CAMP_REFS[-1].code, "Another Resort"))
    assert prompt_fingerprint(renamed) != PROMPT_FINGERPRINT
    with pytest.raises(StalePromptVersionError, match="bump PROMPT_VERSION"):
        check_prompt_version(renamed)


def test_a_retired_label_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(extractor, "PROMPT_VERSION", "2026-12-22.5")
    with pytest.raises(StalePromptVersionError):
        check_prompt_version(bench.CAMP_REFS)


def test_live_benchmark_refuses_a_stale_label_before_loading(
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
            return []

    monkeypatch.setattr(bench, "OllamaClient", FakeOllama)
    monkeypatch.setattr(extractor, "PROMPT_FINGERPRINT", "0" * 64)  # prompt edited, no bump
    dev = [e for e in email_data.generate() if e.split == "dev"][:1]
    with pytest.raises(StalePromptVersionError):
        bench.run_model("m1", {"dev": dev}, cassettes=tmp_path, base_url="http://ollama.test")
    assert calls == []  # nothing loaded, nothing recorded
    assert list(tmp_path.iterdir()) == []  # no cassette, lock file or archive touched
