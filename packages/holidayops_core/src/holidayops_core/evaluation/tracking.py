"""Experiment tracking: benchmark reports -> local MLflow (and Trackio), offline.

The benchmark JSON files in ``evaluation/reports/`` stay the source of truth. This module maps
each model run in them to params, metrics and tags (pure, tested without MLflow), and logs them
to a local MLflow store (SQLite, ``.mlflow/``) and a local Trackio project (``.trackio/``). Both
folders are gitignored and rebuilt by ``sync``; nothing leaves the machine (telemetry off).

``sync`` is idempotent: a run carries its report path, the report's SHA-256 and the model
name, so a report already logged is skipped and a changed one is logged again. Reports that
hold the test split are refused: the 120-email test split is never run or logged. Every run
is tagged ``provisional``.

The registry entry ``email-extraction`` holds one version per registered model configuration
(Ollama tag + prompt version + the run that measured it); the ``champion`` alias points at the
model in production. Promotion is a human decision (ADR 027): this module never moves an alias
on its own.

CLI (needs the ``tracking`` dependency group)::

    uv run --group tracking python -m holidayops_core.evaluation.tracking sync
    uv run --group tracking python -m holidayops_core.evaluation.tracking champion
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

REPORTS = Path("evaluation/reports")
REPORT_GLOB = "bench-llm*.json"
MLFLOW_DIR = Path(".mlflow")
TRACKIO_DIR = Path(".trackio")
EXPERIMENT = "email-extraction-bench"
TRACKIO_PROJECT = "holidayops-email-extraction"
REGISTERED_MODEL = "email-extraction"
CHAMPION_ALIAS = "champion"
# The champion measured on dev + OOD under prompt .6 (final benchmark, model card).
CHAMPION_REPORT = REPORTS / "prompt-v6" / "qwen3-live" / "bench-llm.json"
CHAMPION_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
FORBIDDEN_SPLITS = frozenset({"test"})
# Set before mlflow, trackio or huggingface_hub is imported: nothing phones home.
QUIET_ENV = {
    "MLFLOW_DISABLE_TELEMETRY": "true",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
    "DO_NOT_TRACK": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "GRADIO_ANALYTICS_ENABLED": "False",
}


class TrackingError(RuntimeError):
    """A report that must not be tracked, or a missing optional dependency."""


@dataclass(frozen=True)
class TrackedRun:
    """One model in one benchmark report, ready to log."""

    name: str
    model: str
    report: str  # repository-relative POSIX path
    params: dict[str, str]
    metrics: dict[str, float]
    tags: dict[str, str] = field(default_factory=dict)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _metric_items(prefix: str, value: Any) -> Iterator[tuple[str, float]]:
    """Flatten numbers (ints, floats, nested dicts) into dotted metric names; skip the rest."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, int | float):
        yield prefix, float(value)
    elif isinstance(value, Mapping):
        for key, inner in value.items():
            yield from _metric_items(f"{prefix}.{key}", inner)


def _safe_key(name: str) -> str:
    # MLflow accepts alphanumerics, _ - . space / ; anything else (e.g. ':') becomes '_'.
    return "".join(c if c.isalnum() or c in "_-./ " else "_" for c in name)


def runs_from_report(path: Path, root: Path = Path()) -> list[TrackedRun]:
    """Map every model run of one ``bench-llm*.json`` report to a TrackedRun."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    relative = path.resolve().relative_to(root.resolve()).as_posix()
    digest = _sha256(path)
    out: list[TrackedRun] = []
    for model, data in sorted(payload.get("models", {}).items()):
        splits = sorted(data.get("summaries", {}))
        if FORBIDDEN_SPLITS & set(splits):
            raise TrackingError(f"{relative} holds the test split: never tracked")
        metrics: dict[str, float] = {}
        for split in splits:
            for key, number in _metric_items(split, data["summaries"][split]):
                metrics[_safe_key(key)] = number
        for key, number in _metric_items("vram", data.get("vram") or {}):
            metrics[_safe_key(key)] = number
        for key, number in _metric_items("memory", data.get("memory") or {}):
            if not key.startswith("memory.readings"):
                metrics[_safe_key(key)] = number
        params = {
            "model": model,
            "prompt_version": str(payload.get("prompt_version")),
            "splits": ",".join(splits),
            "report": relative,
            "winner": str(payload.get("winner") == model).lower(),
        }
        tags = {
            "provisional": "true",
            "test_split": "never",
            "source": "report",
            "report_sha256": digest,
            "report": relative,
            "model": model,
            "prompt_version": params["prompt_version"],
        }
        out.append(TrackedRun(f"{relative} :: {model}", model, relative, params, metrics, tags))
    return out


def discover(reports: Path = REPORTS, root: Path = Path()) -> list[TrackedRun]:
    """Every model run of every benchmark report under ``reports``, in a stable order."""
    runs: list[TrackedRun] = []
    for path in sorted(reports.rglob(REPORT_GLOB)):
        runs.extend(runs_from_report(path, root))
    return runs


def quiet_environment(environ: dict[str, str] | None = None, base: Path = Path()) -> None:
    """Point Trackio and the HF cache into the repository and switch telemetry off."""
    env = os.environ if environ is None else environ
    for key, value in QUIET_ENV.items():
        env.setdefault(key, value)
    # Trackio stores under TRACKIO_DIR, else HF_HOME/trackio: keep both inside the repo.
    env["TRACKIO_DIR"] = str((base / TRACKIO_DIR).resolve())
    env.setdefault("HF_HOME", str((base / TRACKIO_DIR / "hf-home").resolve()))


def tracking_uri(base: Path = Path()) -> str:
    return "sqlite:///" + (base / MLFLOW_DIR / "mlflow.db").resolve().as_posix()


def artifact_root(base: Path = Path()) -> str:
    return (base / MLFLOW_DIR / "artifacts").resolve().as_uri()


class MlflowSink:
    """Logs TrackedRuns to MLflow; ``mlflow`` is injected so tests can use a fake."""

    def __init__(self, mlflow: Any, base: Path = Path()) -> None:
        self.mlflow = mlflow
        self.base = base
        (base / MLFLOW_DIR).mkdir(parents=True, exist_ok=True)
        mlflow.set_tracking_uri(tracking_uri(base))
        self.client = mlflow.MlflowClient()
        found = self.client.get_experiment_by_name(EXPERIMENT)
        self.experiment_id = (
            found.experiment_id
            if found is not None
            else self.client.create_experiment(EXPERIMENT, artifact_location=artifact_root(base))
        )

    def logged(self, run: TrackedRun) -> str | None:
        """The id of the run already logged for this report (path + content) and model."""
        query = " and ".join(
            f"tags.{key} = '{run.tags[key]}'" for key in ("report", "report_sha256", "model")
        )
        found = self.client.search_runs([self.experiment_id], filter_string=query, max_results=1)
        return found[0].info.run_id if found else None

    def log(self, run: TrackedRun) -> str:
        with self.mlflow.start_run(experiment_id=self.experiment_id, run_name=run.name) as active:
            self.mlflow.log_params(run.params)
            self.mlflow.log_metrics(run.metrics)
            self.mlflow.set_tags(run.tags)
            self.mlflow.log_artifact(str(self.base / run.report), artifact_path="report")
            return str(active.info.run_id)

    def register(self, run_id: str, run: TrackedRun, alias: str | None = None) -> str:
        """Register the run's model configuration as a version of ``email-extraction``."""
        config = {
            "ollama_tag": run.model,
            "prompt_version": run.params["prompt_version"],
            "report": run.report,
        }
        with self.mlflow.start_run(run_id=run_id):
            self.mlflow.log_dict(config, "model-config/config.json")
        if not list(self.client.search_registered_models(f"name = '{REGISTERED_MODEL}'")):
            self.client.create_registered_model(
                REGISTERED_MODEL,
                description="Ollama model + prompt version used for email field extraction.",
            )
        source = f"runs:/{run_id}/model-config"
        for version in self.client.search_model_versions(f"name = '{REGISTERED_MODEL}'"):
            if version.run_id == run_id:
                number = str(version.version)
                break
        else:
            created = self.client.create_model_version(
                REGISTERED_MODEL, source, run_id=run_id, tags={"ollama_tag": run.model}
            )
            number = str(created.version)
        if alias is not None:
            self.client.set_registered_model_alias(REGISTERED_MODEL, alias, number)
        return number


class TrackioSink:
    """Logs TrackedRuns to a local Trackio project; ``trackio`` is injected."""

    def __init__(self, trackio: Any) -> None:
        self.trackio = trackio

    def log(self, run: TrackedRun) -> None:
        config = {**run.params, **run.tags}
        self.trackio.init(project=TRACKIO_PROJECT, name=run.name, config=config)
        try:
            self.trackio.log(run.metrics)
        finally:
            self.trackio.finish()


def sync(
    runs: Sequence[TrackedRun], mlflow_sink: MlflowSink, trackio_sink: TrackioSink | None
) -> tuple[int, int]:
    """Log the runs not logged yet; return (logged, skipped)."""
    logged = skipped = 0
    for run in runs:
        if mlflow_sink.logged(run) is not None:
            skipped += 1
            continue
        mlflow_sink.log(run)
        if trackio_sink is not None:
            trackio_sink.log(run)
        logged += 1
    return logged, skipped


def champion(runs: Sequence[TrackedRun], mlflow_sink: MlflowSink) -> str:
    """Register the production model (qwen3, prompt .6) and point ``champion`` at it."""
    report = CHAMPION_REPORT.as_posix()
    chosen = [r for r in runs if r.report == report and r.model == CHAMPION_MODEL]
    if not chosen:
        raise TrackingError(f"no run for {CHAMPION_MODEL} in {report}")
    run_id = mlflow_sink.logged(chosen[0]) or mlflow_sink.log(chosen[0])
    return mlflow_sink.register(run_id, chosen[0], alias=CHAMPION_ALIAS)


def _import(name: str) -> ModuleType:
    try:
        return importlib.import_module(name)
    except ImportError as exc:  # optional group not installed
        hint = "uv run --group tracking python -m holidayops_core.evaluation.tracking ..."
        raise TrackingError(f"{name} is not installed; run: {hint}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m holidayops_core.evaluation.tracking")
    parser.add_argument("--reports", type=Path, default=REPORTS)
    parser.add_argument("--no-trackio", action="store_true", help="MLflow only")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync", help="log every benchmark report not logged yet (idempotent)")
    sub.add_parser("champion", help="register qwen3 (prompt .6) with the champion alias")
    args = parser.parse_args(argv)
    quiet_environment()
    runs = discover(args.reports)
    sink = MlflowSink(_import("mlflow"))
    if args.command == "sync":
        trackio = None if args.no_trackio else TrackioSink(_import("trackio"))
        logged, skipped = sync(runs, sink, trackio)
        print(f"{logged} run(s) logged, {skipped} already logged ({len(runs)} in reports)")
    else:
        version = champion(runs, sink)
        print(f"{REGISTERED_MODEL} version {version} -> alias {CHAMPION_ALIAS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
