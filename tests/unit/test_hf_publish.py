"""Hugging Face publishing: refusals, token never printed, dataset content, dry runs.

The env files here are fake temp files; the network is replaced by fakes.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from holidayops_core.evaluation import hf_publish, tracking
from holidayops_core.evaluation.tracking_runs import TrackedRun

FAKE_TOKEN = "hf_fake_token_for_tests_only"


def _env(tmp_path: Path, **values: str) -> Path:
    path = tmp_path / "fake.env"
    lines = ["# comment", "OTHER_SECRET=not-read", *(f"{k}={v}" for k, v in values.items())]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_only_the_hf_keys_are_read(tmp_path: Path) -> None:
    path = _env(tmp_path, HF_TOKEN=f'"{FAKE_TOKEN}"', HF_DATASET_REPO="me/ds")
    path.write_text(path.read_text() + "export HF_TRACKIO_SPACE=me/space\nbroken line\n")
    assert hf_publish.read_env_file(path) == {
        "HF_TOKEN": FAKE_TOKEN,
        "HF_DATASET_REPO": "me/ds",
        "HF_TRACKIO_SPACE": "me/space",
    }


@pytest.mark.parametrize(
    ("command", "values", "missing"),
    [
        ("eval-dataset", {"HF_DATASET_REPO": "me/ds"}, "HF_TOKEN"),
        ("dashboard", {"HF_TRACKIO_SPACE": "me/space"}, "HF_TOKEN"),
        ("eval-dataset", {"HF_TOKEN": FAKE_TOKEN}, "HF_DATASET_REPO"),
        ("dashboard", {"HF_TOKEN": FAKE_TOKEN}, "HF_TRACKIO_SPACE"),
    ],
)
def test_refuses_without_token_or_target_even_in_dry_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    command: str,
    values: dict[str, str],
    missing: str,
) -> None:
    code = hf_publish.main([command, "--dry-run", "--env-file", str(_env(tmp_path, **values))])
    out = capsys.readouterr().out
    assert code == 2
    assert f"REFUSED: {missing} is not set" in out
    assert FAKE_TOKEN not in out


def test_missing_env_file_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert hf_publish.main(["eval-dataset", "--env-file", str(tmp_path / "none.env")]) == 2
    assert "not found" in capsys.readouterr().out


def test_the_token_never_appears_in_a_repr() -> None:
    config = hf_publish.Settings(FAKE_TOKEN, "me/space", "me/ds")
    assert FAKE_TOKEN not in repr(config)
    assert "token=***" in repr(config)


def test_dataset_excludes_test_holdout_and_external_sets() -> None:
    files = hf_publish.dataset_files()
    assert set(files) == {"dev", "validation", "ood", "adversarial"}
    assert len(files["dev"]) == 60
    assert len(files["validation"]) == 60
    assert all(r["split"] == "dev" for r in files["dev"])
    every = [r for rows in files.values() for r in rows]
    assert not any(r["split"] == "test" for r in every)


@pytest.mark.parametrize(
    "name",
    [
        "adversarial_holdout.json",
        "external/tasksource_negatives.json",
        "enron/enron_sample.json",
        "cassettes/x.jsonl",
    ],
)
def test_forbidden_sources_are_refused_before_being_read(name: str) -> None:
    # The path does not exist: the refusal comes first, nothing is opened.
    with pytest.raises(hf_publish.PublishError, match="never be published"):
        hf_publish._rows(Path("evaluation/datasets") / name)


def test_dry_run_stages_the_dataset_and_sends_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    staging = tmp_path / "stage"
    monkeypatch.setattr(hf_publish, "STAGING", staging)
    env = _env(tmp_path, HF_TOKEN=FAKE_TOKEN, HF_DATASET_REPO="me/ds")
    original = hf_publish.publish_dataset

    def no_network(config: Any, dry_run: bool, hub: Any, runs: Any, out: Path = staging) -> str:
        assert dry_run
        return original(config, dry_run, lambda: pytest.fail("network used"), runs, staging)

    monkeypatch.setattr(hf_publish, "publish_dataset", no_network)
    assert hf_publish.main(["eval-dataset", "--dry-run", "--env-file", str(env)]) == 0
    out = capsys.readouterr().out
    assert "dry run: would upload README.md (" in out
    assert "data/dev.jsonl (" in out
    assert "results/benchmarks.json (" in out
    assert FAKE_TOKEN not in out
    dev = (staging / "data" / "dev.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(dev) == 60
    assert json.loads(dev[0])["split"] == "dev"
    card = (staging / "README.md").read_text(encoding="utf-8")
    assert "path: data/validation.jsonl" in card
    for section in ("## Origin and domain", "## Versions", "## Intended use", "## Known limits"):
        assert section in card
    assert "## Licence and attribution" in card
    assert "\nlicense: cc-by-4.0\n" in card and "CC BY 4.0" in card
    assert "ODbL" in card  # Open Food Facts synonyms: not in the dataset, own licence
    assert "The test split (kept unseen" in card
    assert not (staging / "data" / "test.jsonl").exists()
    results = json.loads((staging / "results" / "benchmarks.json").read_text(encoding="utf-8"))
    assert results, "aggregates of the committed reports"
    assert not any(r["split"] in {"enron", "test"} for r in results)
    allowed = {"report", "model", "split", "prompt_version", "provisional", "metrics"}
    for result in results:  # aggregates only: no email text can hide in these fields
        assert set(result) <= allowed | {"attribution"}
        assert all(isinstance(v, float) for v in result["metrics"].values())


def test_real_dataset_publish_uses_a_private_repo(tmp_path: Path) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    class Api:
        def __init__(self, token: str) -> None:
            calls.append(("token", {"same": token == FAKE_TOKEN}))

        def create_repo(self, repo: str, **kw: Any) -> None:
            calls.append(("create_repo", {"repo": repo, **kw}))

        def upload_folder(self, **kw: Any) -> None:
            calls.append(("upload_folder", kw))

    config = hf_publish.Settings(FAKE_TOKEN, "", "me/ds")
    message = hf_publish.publish_dataset(
        config, False, lambda: SimpleNamespace(HfApi=Api), [], tmp_path / "stage"
    )
    assert message.startswith("uploaded README.md")
    assert FAKE_TOKEN not in message
    assert calls[0] == ("token", {"same": True})
    assert calls[1][1] == {
        "repo": "me/ds",
        "repo_type": "dataset",
        "private": True,
        "exist_ok": True,
    }
    assert calls[2][1]["repo_type"] == "dataset"


def test_dashboard_needs_the_local_trackio_store(tmp_path: Path) -> None:
    config = hf_publish.Settings(FAKE_TOKEN, "me/space", "")
    with pytest.raises(hf_publish.PublishError, match="tracking sync first"):
        hf_publish.publish_dashboard(config, True, lambda: None, tmp_path)


def test_dashboard_dry_run_and_real_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store = tmp_path / tracking.TRACKIO_DIR / f"{tracking.TRACKIO_PROJECT}.db"
    store.parent.mkdir()
    store.write_bytes(b"")
    config = hf_publish.Settings(FAKE_TOKEN, "me/space", "")
    dry = hf_publish.publish_dashboard(config, True, lambda: pytest.fail("network"), tmp_path)
    assert dry == f"dry run: would sync {tracking.TRACKIO_PROJECT} to Space me/space"

    synced: dict[str, Any] = {}

    def sync(**kw: Any) -> str:
        synced.update(kw)
        return "https://huggingface.co/spaces/me/space"

    monkeypatch.delenv("HF_TOKEN", raising=False)
    message = hf_publish.publish_dashboard(
        config, False, lambda: SimpleNamespace(sync=sync), tmp_path
    )
    assert synced == {"project": tracking.TRACKIO_PROJECT, "space_id": "me/space", "private": True}
    assert FAKE_TOKEN not in message
    assert message.endswith("(private)")


def test_cli_dashboard_dry_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path, HF_TOKEN=FAKE_TOKEN, HF_TRACKIO_SPACE="me/space")
    monkeypatch.setattr(hf_publish, "publish_dashboard", lambda *a: "dry run: ok")
    assert hf_publish.main(["dashboard", "--dry-run", "--env-file", str(env)]) == 0
    assert capsys.readouterr().out.strip() == "dry run: ok"


def _run(split: str, split_type: str, **tags: str) -> TrackedRun:
    return TrackedRun(
        "n",
        "m:1b",
        split,
        "r.json",
        {"prompt_version": "p"},
        {"field_accuracy": 0.9, "emails": 10.0, "other": 1.0},
        {"split_type": split_type, **tags},
    )


def test_benchmark_results_keep_aggregates_with_attribution_and_drop_enron() -> None:
    runs = [
        _run("dev", "dev"),
        _run("enron", "external", local_only="true"),
        _run("bitext", "external"),
        _run("unknown-set", "external"),
    ]
    results = hf_publish.benchmark_results(runs)
    assert [r["split"] for r in results] == ["dev", "bitext"]
    assert results[0]["metrics"] == {"emails": 10.0, "field_accuracy": 0.9}
    assert results[0]["provisional"] is True
    assert "attribution" not in results[0]
    assert "CDLA-Sharing-1.0" in results[1]["attribution"]
