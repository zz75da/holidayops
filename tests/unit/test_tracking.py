"""Experiment tracking: report -> params/metrics/tags mapping, idempotent sync, champion alias.

MLflow and Trackio are injected as fakes, so these tests run without the tracking group.
"""

import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from holidayops_core.evaluation import tracking

SUMMARY = {
    "emails": 10,
    "field_accuracy": 0.9,
    "per_field": {"adults": 1.0, "notes": None},
    "health_recall": None,
    "grounding": {"exact": 7},
    "latency_p50_ms": 3000,
}


def _report(path: Path, splits: tuple[str, ...] = ("dev", "ood"), model: str = "m:1b") -> Path:
    payload = {
        "prompt_version": "2026-12-22.6",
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
    return path


def test_a_report_maps_to_params_metrics_and_provisional_tags(tmp_path: Path) -> None:
    path = _report(tmp_path / "reports" / "bench-llm.json")
    (run,) = tracking.runs_from_report(path, tmp_path)
    assert run.params == {
        "model": "m:1b",
        "prompt_version": "2026-12-22.6",
        "splits": "dev,ood",
        "report": "reports/bench-llm.json",
        "winner": "true",
    }
    assert run.metrics["dev.field_accuracy"] == 0.9
    assert run.metrics["ood.per_field.adults"] == 1.0
    assert run.metrics["dev.grounding.exact"] == 7.0
    assert run.metrics["vram.size_gb"] == 2.5
    assert run.metrics["memory.min_free_ram_gb"] == 3.0
    # None values and raw memory readings are not metrics.
    assert "dev.health_recall" not in run.metrics
    assert "dev.per_field.notes" not in run.metrics
    assert not any(k.startswith("memory.readings") for k in run.metrics)
    assert run.tags["provisional"] == "true"
    assert run.tags["test_split"] == "never"
    assert len(run.tags["report_sha256"]) == 64


def test_a_report_with_the_test_split_is_refused(tmp_path: Path) -> None:
    path = _report(tmp_path / "bench-llm-test.json", splits=("dev", "test"))
    with pytest.raises(tracking.TrackingError, match="test split"):
        tracking.runs_from_report(path, tmp_path)


def test_metric_names_are_mlflow_safe() -> None:
    assert tracking._safe_key("dev.per_language.fr:CA") == "dev.per_language.fr_CA"
    assert dict(tracking._metric_items("x", {"a": True, "b": 2})) == {"x.b": 2.0}


def test_discover_walks_subfolders_in_a_stable_order(tmp_path: Path) -> None:
    _report(tmp_path / "r" / "b" / "bench-llm.json", model="b:1")
    _report(tmp_path / "r" / "a" / "bench-llm-smoke10.json", model="a:1")
    (tmp_path / "r" / "final-benchmark.json").write_text("{}", encoding="utf-8")
    runs = tracking.discover(tmp_path / "r", tmp_path)
    assert [r.report for r in runs] == ["r/a/bench-llm-smoke10.json", "r/b/bench-llm.json"]


def test_the_real_reports_never_hold_the_test_split() -> None:
    runs = tracking.discover()
    assert runs, "the committed benchmark reports are tracked"
    assert all("test" not in r.params["splits"].split(",") for r in runs)
    assert any(
        r.report == tracking.CHAMPION_REPORT.as_posix() and r.model == tracking.CHAMPION_MODEL
        for r in runs
    )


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

    def search_runs(self, _ids: list[str], filter_string: str, max_results: int) -> list[Any]:
        wanted = dict(
            part.removeprefix("tags.").split(" = ") for part in filter_string.split(" and ")
        )
        wanted = {k: v.strip("'") for k, v in wanted.items()}
        hits = [
            SimpleNamespace(info=SimpleNamespace(run_id=rid))
            for rid, run in self.store["runs"].items()
            if all(run["tags"].get(k) == v for k, v in wanted.items())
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
    def start_run(**kwargs: Any) -> Any:
        rid = kwargs.get("run_id") or f"run{len(store['runs']) + 1}"
        store["runs"].setdefault(rid, {"tags": {}, "params": {}, "metrics": {}, "artifacts": []})
        current["id"] = rid
        yield SimpleNamespace(info=SimpleNamespace(run_id=rid))

    def _run() -> dict[str, Any]:
        run: dict[str, Any] = store["runs"][current["id"]]
        return run

    fake.set_tracking_uri = lambda uri: store.__setitem__("uri", uri)
    fake.MlflowClient = lambda: FakeClient(store)
    fake.start_run = start_run

    def _updater(key: str) -> Any:
        def update(values: dict[str, Any]) -> None:
            _run()[key].update(values)  # the run current at call time, not at definition

        return update

    fake.log_params = _updater("params")
    fake.log_metrics = _updater("metrics")
    fake.set_tags = _updater("tags")
    fake.log_artifact = lambda p, artifact_path: _run()["artifacts"].append((artifact_path, p))
    fake.log_dict = lambda d, name: store["dicts"].append((d, name))
    return fake, store


def test_sync_logs_each_run_once_to_mlflow_and_trackio(tmp_path: Path) -> None:
    _report(tmp_path / "reports" / "bench-llm.json")
    _report(tmp_path / "reports" / "copy" / "bench-llm.json")  # same bytes, other path
    runs = tracking.discover(tmp_path / "reports", tmp_path)
    fake, store = _fake_mlflow()
    sink = tracking.MlflowSink(fake, tmp_path)
    calls: list[str] = []
    trackio = SimpleNamespace()
    trackio.init = lambda **kw: calls.append(f"init {kw['name']}")
    trackio.log = lambda metrics: calls.append(f"log {len(metrics)}")
    trackio.finish = lambda: calls.append("finish")

    assert tracking.sync(runs, sink, tracking.TrackioSink(trackio)) == (2, 0)
    assert tracking.sync(runs, sink, tracking.TrackioSink(trackio)) == (0, 2)
    assert len(store["runs"]) == 2
    assert calls.count("finish") == 2
    assert store["uri"].startswith("sqlite:///")
    assert store["artifact_location"].startswith("file:")
    assert (tmp_path / ".mlflow").is_dir()
    first = store["runs"]["run1"]
    assert first["tags"]["provisional"] == "true"
    assert first["artifacts"] == [("report", str(tmp_path / "reports/bench-llm.json"))]


def test_trackio_run_is_finished_even_if_logging_fails() -> None:
    trackio = SimpleNamespace()
    finished: list[bool] = []
    trackio.init = lambda **kw: None

    def boom(_metrics: dict[str, float]) -> None:
        raise OSError("disk")

    trackio.log = boom
    trackio.finish = lambda: finished.append(True)
    run = tracking.TrackedRun("n", "m", "r", {}, {"a": 1.0})
    with pytest.raises(OSError, match="disk"):
        tracking.TrackioSink(trackio).log(run)
    assert finished == [True]


def test_champion_registers_one_version_and_sets_the_alias(tmp_path: Path) -> None:
    report = tmp_path / tracking.CHAMPION_REPORT
    _report(report, model=tracking.CHAMPION_MODEL)
    runs = tracking.discover(tmp_path / "evaluation" / "reports", tmp_path)
    fake, store = _fake_mlflow()
    sink = tracking.MlflowSink(fake, tmp_path)
    assert tracking.champion(runs, sink) == "1"
    assert tracking.champion(runs, sink) == "1"  # idempotent: no second version
    assert store["registered"] == [tracking.REGISTERED_MODEL]
    assert store["aliases"] == {"champion": "1"}
    assert store["sources"] == ["runs:/run1/model-config"]
    config, name = store["dicts"][0]
    assert name == "model-config/config.json"
    assert config["ollama_tag"] == tracking.CHAMPION_MODEL
    # Existing experiment is reused by a second sink.
    assert tracking.MlflowSink(fake, tmp_path).experiment_id == "1"


def test_champion_needs_its_report(tmp_path: Path) -> None:
    fake, _store = _fake_mlflow()
    with pytest.raises(tracking.TrackingError, match="no run"):
        tracking.champion([], tracking.MlflowSink(fake, tmp_path))


def test_missing_optional_group_gives_a_hint() -> None:
    with pytest.raises(tracking.TrackingError, match="--group tracking"):
        tracking._import("holidayops_no_such_module")


def test_cli_sync_and_champion_with_fakes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    _report(tmp_path / tracking.CHAMPION_REPORT, model=tracking.CHAMPION_MODEL)
    fake, _store = _fake_mlflow()
    trackio = SimpleNamespace()
    trackio.init = lambda **kw: None
    trackio.log = lambda metrics: None
    trackio.finish = lambda: None
    modules = {"mlflow": fake, "trackio": trackio}
    monkeypatch.setattr(tracking, "_import", modules.__getitem__)
    for key in ("TRACKIO_DIR", "HF_HOME", *tracking.QUIET_ENV):
        monkeypatch.delenv(key, raising=False)
    assert tracking.main(["sync"]) == 0
    assert tracking.main(["champion"]) == 0
    out = capsys.readouterr().out
    assert "1 run(s) logged, 0 already logged" in out
    assert "email-extraction version 1 -> alias champion" in out
