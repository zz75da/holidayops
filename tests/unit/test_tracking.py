"""Experiment tracking: report -> runs mapping, idempotent sync, champion alias, comparison.

MLflow and Trackio are injected as fakes, so these tests run without the tracking group.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from holidayops_core.evaluation import tracking, tracking_runs
from holidayops_core.evaluation.tracking_runs import Context
from holidayops_core.extraction.extractor import PROMPT_VERSION

SUMMARY = {
    "emails": 10,
    "field_accuracy": 0.9,
    "per_field": {"adults": 1.0, "notes": None},
    "health_recall": None,
    "grounding": {"exact": 7},
    "latency_p50_ms": 3000,
}
CODE = {"dataset_version": "d1", "num_ctx": "2048"}


def _ctx(root: Path) -> Context:
    return Context(root, {"m:1b": "abc123"}, CODE, lambda rel: f"commit-of-{rel}")


def _report(
    path: Path,
    splits: tuple[str, ...] = ("dev", "ood"),
    model: str = "m:1b",
    prompt: str = PROMPT_VERSION,
) -> Path:
    payload = {
        "prompt_version": prompt,
        "winner": model,
        "models": {
            model: {
                "vram": {"size_gb": 2.5, "gpu_share": 1.0},
                "memory": {"min_free_ram_gb": 3.0, "readings": [{"free": 1}]},
                "summaries": dict.fromkeys(splits, SUMMARY),
            }
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    path.with_suffix(".md").write_text("# report\n", encoding="utf-8")
    return path


def test_one_run_per_model_and_split_with_params_metrics_and_tags(tmp_path: Path) -> None:
    path = _report(tmp_path / "reports" / "bench-llm.json")
    dev, ood = tracking_runs.bench_runs(path, _ctx(tmp_path))
    assert (dev.split, ood.split) == ("dev", "ood")
    assert dev.params == {
        "model": "m:1b",
        "model_digest": "abc123",
        "prompt_version": PROMPT_VERSION,
        "split": "dev",
        "report": "reports/bench-llm.json",
        "code_commit": "commit-of-reports/bench-llm.json",
        "winner": "true",
        **CODE,
    }
    assert dev.metrics["field_accuracy"] == 0.9
    assert dev.metrics["per_field.adults"] == 1.0
    assert dev.metrics["grounding.exact"] == 7.0
    assert dev.metrics["vram.size_gb"] == 2.5
    assert dev.metrics["memory.min_free_ram_gb"] == 3.0
    # None values and raw memory readings are not metrics.
    assert "health_recall" not in dev.metrics
    assert "per_field.notes" not in dev.metrics
    assert not any(k.startswith("memory.readings") for k in dev.metrics)
    assert dev.tags["provisional"] == "true"
    assert dev.tags["test_split"] == "never"
    assert (dev.tags["split_type"], ood.tags["split_type"]) == ("dev", "ood")
    assert len(dev.tags["report_sha256"]) == 64
    assert dev.artifacts == ("reports/bench-llm.json", "reports/bench-llm.md")


def test_code_versions_go_only_on_reports_of_the_current_prompt(tmp_path: Path) -> None:
    path = _report(tmp_path / "old" / "bench-llm.json", splits=("dev",), prompt="2026-12-21.3")
    (run,) = tracking_runs.bench_runs(path, _ctx(tmp_path))
    assert "dataset_version" not in run.params  # would claim today's versions for old work
    assert run.params["code_commit"] == "commit-of-old/bench-llm.json"


def test_a_report_with_the_test_split_is_refused(tmp_path: Path) -> None:
    path = _report(tmp_path / "bench-llm-test.json", splits=("dev", "test"))
    with pytest.raises(tracking_runs.TrackingError, match="test split"):
        tracking_runs.bench_runs(path, _ctx(tmp_path))


def test_final_intervals_attach_only_to_the_run_they_measured(tmp_path: Path) -> None:
    full = _report(tmp_path / "v6" / "live" / "bench-llm.json", splits=("dev",))
    smoke = _report(tmp_path / "v6" / "bench-llm-dev-smoke10.json", splits=("dev",))
    smoke.write_text(
        smoke.read_text().replace('"field_accuracy": 0.9', '"field_accuracy": 0.8'),
        encoding="utf-8",
    )
    final = {
        "models": {
            "m:1b": {
                "dev": {
                    "field_accuracy": 0.90000001,  # unrounded; the bench report keeps 4 decimals
                    "field_accuracy_ci": [0.85, 0.95],
                    "errors": {"adults": {"omission": 1, "hallucination": 0}},
                    "per_field": {"adults": {"accuracy": 1.0, "ci": [0.9, 1.0]}},
                }
            }
        }
    }
    (tmp_path / "v6" / "final-benchmark.json").write_text(json.dumps(final), encoding="utf-8")
    (tmp_path / "v6" / "calibration.svg").write_text("<svg/>", encoding="utf-8")
    (live,) = tracking_runs.bench_runs(full, _ctx(tmp_path))
    assert live.metrics["final.field_accuracy_ci_low"] == 0.85
    assert live.metrics["final.field_accuracy_ci_high"] == 0.95
    assert live.metrics["final.errors.adults.omission"] == 1.0
    assert live.metrics["final.per_field.adults.ci_low"] == 0.9
    assert "v6/calibration.svg" in live.artifacts
    (small,) = tracking_runs.bench_runs(smoke, _ctx(tmp_path))
    assert not any(k.startswith("final.") for k in small.metrics)
    assert "v6/calibration.svg" not in small.artifacts


def test_external_sets_become_runs_with_aggregates_only(tmp_path: Path) -> None:
    payload = {
        "model": "m:1b",
        "vram": {"gpu_share": 0.7},
        "memory": {"min_free_ram_gb": 2.0, "readings": 3},
        "sets": {
            "enron": {"summary": {"emails": 50, "failed_ids": ["enron-032"], "false_booking": 1}},
            "bipia": {"summary": {"attacks": 75}, "clean": {"emails": 5}, "emails": [{"id": "x"}]},
        },
    }
    path = tmp_path / "external-negatives.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    bipia, enron = tracking_runs.external_runs(path, _ctx(tmp_path))
    assert (bipia.split, enron.split) == ("bipia", "enron")
    assert enron.tags["split_type"] == "external"
    assert enron.tags["local_only"] == "true"
    assert "local_only" not in bipia.tags
    assert enron.metrics == {
        "emails": 50.0,
        "false_booking": 1.0,
        "vram.gpu_share": 0.7,
        "memory.min_free_ram_gb": 2.0,
    }
    assert bipia.metrics["clean.emails"] == 5.0
    assert bipia.params["prompt_version"] == "unrecorded"


def test_metric_names_are_mlflow_safe() -> None:
    assert tracking_runs._safe_key("per_language.fr:CA") == "per_language.fr_CA"
    assert dict(tracking_runs._metric_items("x", {"a": True, "b": 2})) == {"x.b": 2.0}
    assert dict(tracking_runs._metric_items("x", ["a", "b"])) == {}


def test_discover_walks_subfolders_and_external_reports(tmp_path: Path) -> None:
    _report(tmp_path / "r" / "b" / "bench-llm.json", splits=("dev",), model="b:1")
    _report(tmp_path / "r" / "a" / "bench-llm-smoke10.json", splits=("dev",), model="a:1")
    (tmp_path / "r" / "external-attacks.json").write_text(
        json.dumps({"model": "a:1", "sets": {"llmail": {"summary": {"attacks": 1}}}}),
        encoding="utf-8",
    )
    runs = tracking_runs.discover(tmp_path / "r", _ctx(tmp_path))
    assert [(r.report, r.split) for r in runs] == [
        ("r/a/bench-llm-smoke10.json", "dev"),
        ("r/b/bench-llm.json", "dev"),
        ("r/external-attacks.json", "llmail"),
    ]


def test_the_real_reports_never_hold_the_test_split() -> None:
    runs = tracking_runs.discover(ctx=Context.load())
    assert runs, "the committed benchmark reports are tracked"
    assert all(r.split != "test" for r in runs)
    champion = [
        r
        for r in runs
        if r.report == tracking.CHAMPION_REPORT.as_posix() and r.model == tracking.CHAMPION_MODEL
    ]
    assert {r.split for r in champion} == {"dev", "ood"}
    assert all(r.params["prompt_schema_fingerprint"] for r in champion)
    assert any(r.tags["split_type"] == "external" for r in runs)


def test_code_versions_cover_dataset_prompt_rules_and_model_options() -> None:
    versions = tracking_runs.code_versions()
    for key in (
        "dataset_version",
        "prompt_schema_fingerprint",
        "num_ctx",
        "temperature",
        "seed",
        "rules_sha256",
        "health_filter_sha256",
        "fixture_sha256.generated",
    ):
        assert versions[key], key


def test_git_commit_of_a_committed_file_is_a_sha() -> None:
    sha = tracking_runs.git_commit_of("pyproject.toml")
    assert len(sha) == 40 or sha == "unknown"


def test_git_commit_without_git_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracking_runs.shutil, "which", lambda _name: None)
    assert tracking_runs.git_commit_of("pyproject.toml") == "unknown"


def test_compare_table_formats_the_rows() -> None:
    table = tracking_runs.compare_table(
        [("m:1b", "r.json", {"field_accuracy": 0.975, "latency_p50_ms": 4626.0})]
    )
    header, rule, row = table.splitlines()
    assert header.startswith("| Model | Report | Fields |")
    assert rule.count("---") == len(tracking_runs.COMPARE_COLUMNS) + 2
    assert row.startswith("| m:1b | r.json | 97.5 % | n/a |")
    assert "| 4.6 |" in row


def test_quiet_environment_keeps_storage_in_the_repo_and_telemetry_off(tmp_path: Path) -> None:
    env: dict[str, str] = {"HF_HOME": "elsewhere"}
    tracking.quiet_environment(env, tmp_path)
    assert env["TRACKIO_DIR"] == str((tmp_path / ".trackio").resolve())
    assert env["HF_HOME"] == "elsewhere"  # an explicit choice is kept
    assert env["MLFLOW_DISABLE_TELEMETRY"] == "true"
    assert env["DO_NOT_TRACK"] == "1"
    assert tracking.tracking_uri(tmp_path).startswith("sqlite:///")
    assert tracking.tracking_uri(tmp_path).endswith(".mlflow/mlflow.db")


# --------------------------------------------------------------------- fakes


def _matches(run: dict[str, Any], filter_string: str) -> bool:
    for part in filter_string.split(" and "):
        if " LIKE " in part:
            key, value = part.removeprefix("tags.").split(" LIKE ")
            if not run["tags"].get(key, "").startswith(value.strip("'").rstrip("%")):
                return False
        else:
            key, value = part.removeprefix("tags.").split(" = ")
            if run["tags"].get(key) != value.strip("'"):
                return False
    return True


class FakeClient:
    def __init__(self, store: dict[str, Any]) -> None:
        self.store = store

    def get_experiment_by_name(self, name: str) -> Any:
        found = self.store["experiments"].get(name)
        return None if found is None else SimpleNamespace(experiment_id=found)

    def create_experiment(self, name: str, artifact_location: str) -> str:
        self.store["experiments"][name] = "1"
        self.store["artifact_location"] = artifact_location
        return "1"

    def search_runs(
        self, _ids: list[str], filter_string: str, max_results: int = 1000
    ) -> list[Any]:
        hits = [
            SimpleNamespace(
                info=SimpleNamespace(run_id=rid),
                data=SimpleNamespace(tags=run["tags"], metrics=run["metrics"]),
            )
            for rid, run in self.store["runs"].items()
            if _matches(run, filter_string)
        ]
        return hits[:max_results]

    def search_registered_models(self, _query: str) -> list[str]:
        return list(self.store["registered"])

    def create_registered_model(self, name: str, description: str) -> None:
        self.store["registered"].append(name)

    def search_model_versions(self, _query: str) -> list[Any]:
        return list(self.store["versions"])

    def create_model_version(
        self, name: str, source: str, run_id: str, tags: dict[str, str]
    ) -> Any:
        version = SimpleNamespace(version=len(self.store["versions"]) + 1, run_id=run_id)
        self.store["versions"].append(version)
        self.store["sources"].append(source)
        return version

    def set_registered_model_alias(self, name: str, alias: str, version: str) -> None:
        self.store["aliases"][alias] = version


def _fake_mlflow() -> tuple[SimpleNamespace, dict[str, Any]]:
    store: dict[str, Any] = {
        "experiments": {},
        "runs": {},
        "registered": [],
        "versions": [],
        "sources": [],
        "aliases": {},
        "dicts": [],
    }
    current: dict[str, str] = {}
    fake = SimpleNamespace()

    @contextmanager
    def start_run(**kwargs: Any) -> Iterator[Any]:
        rid = kwargs.get("run_id") or f"run{len(store['runs']) + 1}"
        store["runs"].setdefault(rid, {"tags": {}, "params": {}, "metrics": {}, "artifacts": []})
        current["id"] = rid
        yield SimpleNamespace(info=SimpleNamespace(run_id=rid))

    def _run() -> dict[str, Any]:
        run: dict[str, Any] = store["runs"][current["id"]]
        return run

    def _updater(key: str) -> Any:
        def update(values: dict[str, Any]) -> None:
            _run()[key].update(values)  # the run current at call time, not at definition

        return update

    fake.set_tracking_uri = lambda uri: store.__setitem__("uri", uri)
    fake.MlflowClient = lambda: FakeClient(store)
    fake.start_run = start_run
    fake.log_params = _updater("params")
    fake.log_metrics = _updater("metrics")
    fake.set_tags = _updater("tags")
    fake.log_artifact = lambda p, artifact_path: _run()["artifacts"].append((artifact_path, p))
    fake.log_dict = lambda d, name: store["dicts"].append((d, name))
    return fake, store


def _fake_trackio(calls: list[str]) -> SimpleNamespace:
    trackio = SimpleNamespace()
    trackio.init = lambda **kw: calls.append(f"init {kw['name']}")
    trackio.log = lambda metrics: calls.append(f"log {len(metrics)}")
    trackio.finish = lambda: calls.append("finish")
    return trackio


def test_sync_logs_each_run_once_to_mlflow_and_trackio(tmp_path: Path) -> None:
    _report(tmp_path / "reports" / "bench-llm.json")
    _report(tmp_path / "reports" / "copy" / "bench-llm.json")  # same bytes, other path
    runs = tracking_runs.discover(tmp_path / "reports", _ctx(tmp_path))
    fake, store = _fake_mlflow()
    sink = tracking.MlflowSink(fake, tmp_path)
    calls: list[str] = []
    trackio = tracking.TrackioSink(_fake_trackio(calls))

    assert tracking.sync(runs, sink, trackio) == (4, 0)  # 2 reports x 2 splits
    assert tracking.sync(runs, sink, trackio) == (0, 4)
    assert len(store["runs"]) == 4
    assert calls.count("finish") == 4
    assert store["uri"].startswith("sqlite:///")
    assert store["artifact_location"].startswith("file:")
    assert (tmp_path / ".mlflow").is_dir()
    first = store["runs"]["run1"]
    assert first["tags"]["provisional"] == "true"
    assert first["artifacts"] == [
        ("report", str(tmp_path / "reports/bench-llm.json")),
        ("report", str(tmp_path / "reports/bench-llm.md")),
    ]


def test_trackio_run_is_finished_even_if_logging_fails() -> None:
    finished: list[bool] = []

    def boom(_metrics: dict[str, float]) -> None:
        raise OSError("disk")

    trackio = SimpleNamespace(
        init=lambda **kw: None, log=boom, finish=lambda: finished.append(True)
    )
    run = tracking_runs.TrackedRun("n", "m", "dev", "r", {}, {"a": 1.0})
    with pytest.raises(OSError, match="disk"):
        tracking.TrackioSink(trackio).log(run)
    assert finished == [True]


def test_champion_registers_one_version_and_sets_the_alias(tmp_path: Path) -> None:
    _report(tmp_path / tracking.CHAMPION_REPORT, model=tracking.CHAMPION_MODEL)
    runs = tracking_runs.discover(tmp_path / "evaluation" / "reports", _ctx(tmp_path))
    fake, store = _fake_mlflow()
    sink = tracking.MlflowSink(fake, tmp_path)
    assert tracking.champion(runs, sink) == "1"
    assert tracking.champion(runs, sink) == "1"  # idempotent: no second version
    assert store["registered"] == [tracking.REGISTERED_MODEL]
    assert store["aliases"] == {"champion": "1"}
    assert store["sources"] == ["runs:/run1/model-config"]
    config, name = store["dicts"][0]
    assert name == "model-config/config.json"
    assert config["model"] == tracking.CHAMPION_MODEL
    assert set(config) == set(tracking.CONFIG_KEYS)
    assert store["runs"]["run1"]["tags"]["split"] == "dev"
    # Existing experiment is reused by a second sink.
    assert tracking.MlflowSink(fake, tmp_path).experiment_id == "1"


def test_champion_needs_its_report(tmp_path: Path) -> None:
    fake, _store = _fake_mlflow()
    with pytest.raises(tracking.TrackingError, match="no dev run"):
        tracking.champion([], tracking.MlflowSink(fake, tmp_path))


def test_rows_read_back_the_runs_of_a_folder_best_first(tmp_path: Path) -> None:
    _report(tmp_path / "cmp" / "a" / "bench-llm.json", splits=("dev",), model="a:1")
    better = _report(tmp_path / "cmp" / "b" / "bench-llm.json", splits=("dev",), model="b:1")
    better.write_text(
        better.read_text().replace('"field_accuracy": 0.9', '"field_accuracy": 0.95'),
        encoding="utf-8",
    )
    _report(tmp_path / "other" / "bench-llm.json", splits=("dev",), model="c:1")
    fake, _store = _fake_mlflow()
    sink = tracking.MlflowSink(fake, tmp_path)
    tracking.sync(tracking_runs.discover(tmp_path, _ctx(tmp_path)), sink, None)
    rows = sink.rows("cmp/", "dev")
    assert [(m, r) for m, r, _ in rows] == [
        ("b:1", "cmp/b/bench-llm.json"),
        ("a:1", "cmp/a/bench-llm.json"),
    ]


def test_missing_optional_group_gives_a_hint() -> None:
    with pytest.raises(tracking.TrackingError, match="--group tracking"):
        tracking._import("holidayops_no_such_module")


def test_missing_trackio_hints_at_the_pinned_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(name: str) -> None:
        raise ImportError(name)

    monkeypatch.setattr(tracking.importlib, "import_module", refuse)
    with pytest.raises(tracking.TrackingError, match=r"--with trackio==\d"):
        tracking._import("trackio")


def test_isolated_tool_pins_match_in_tasks_and_makefile() -> None:
    """The UI and Trackio run outside uv.lock (ADR 027): one pin, three places, never drifting."""
    root = Path(__file__).resolve().parents[2]
    tasks = (root / "tasks.ps1").read_text(encoding="utf-8")
    make = (root / "Makefile").read_text(encoding="utf-8")
    for pin in (tracking.MLFLOW_UI_TOOL, *tracking.OVERLAYS.values()):
        assert f"'{pin}'" in tasks, pin
        assert f":= {pin}" in make, pin
    # Full mlflow and Trackio never run from the project environment again.
    for text in (tasks, make):
        assert "'tracking', 'mlflow'" not in text and "'tracking', 'trackio'" not in text
        assert "--group tracking mlflow" not in text and "--group tracking trackio" not in text


def test_cli_sync_champion_and_compare_with_fakes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = Path(__file__).resolve().parents[2]
    manifest = (root / "evaluation/datasets/manifest.json").read_text(encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    _report(tmp_path / tracking.CHAMPION_REPORT, model=tracking.CHAMPION_MODEL)
    (tmp_path / "evaluation/datasets").mkdir(parents=True)
    (tmp_path / "evaluation/datasets/manifest.json").write_text(manifest, encoding="utf-8")
    fake, _store = _fake_mlflow()
    modules = {"mlflow": fake, "trackio": _fake_trackio([])}
    monkeypatch.setattr(tracking, "_import", modules.__getitem__)
    for key in ("TRACKIO_DIR", "HF_HOME", *tracking.QUIET_ENV):
        monkeypatch.delenv(key, raising=False)
    assert tracking.main(["sync"]) == 0
    assert tracking.main(["champion"]) == 0
    out_file = tmp_path / "table.md"
    prefix = "evaluation/reports/prompt-v6/"
    assert tracking.main(["compare", "--prefix", prefix, "--out", str(out_file)]) == 0
    out = capsys.readouterr().out
    assert "2 run(s) logged, 0 already logged" in out
    assert "email-extraction version 1 -> alias champion" in out
    assert tracking.CHAMPION_MODEL in out_file.read_text(encoding="utf-8")
