"""Experiment tracking: benchmark reports -> local MLflow (and Trackio), offline.

The benchmark JSON files in ``evaluation/reports/`` stay the source of truth.
``tracking_runs`` maps each (model, split) of them to params, metrics, tags and artifacts
(pure, tested without MLflow); this module logs them to a local MLflow store (SQLite,
``.mlflow/``) and a local Trackio project (``.trackio/``). Both folders are gitignored and
rebuilt by ``sync``; nothing leaves the machine (telemetry off).

``sync`` is idempotent: a run carries its report path, the report's SHA-256, the model and
the split, so a report already logged is skipped and a changed one is logged again. Reports
that hold the test split are refused: the 120-email test split is never run or logged. Every
run is tagged ``provisional``.

The registry entry ``email-extraction`` holds one version per registered model configuration
(Ollama tag and digest, prompt version and schema fingerprint, rules and filter hashes, the
run that measured it); the ``champion`` alias points at the model in production. Promotion is
a human decision (ADR 027): this module never moves an alias on its own.

CLI (needs the ``tracking`` dependency group)::

    uv run --group tracking python -m holidayops_core.evaluation.tracking sync
    uv run --group tracking python -m holidayops_core.evaluation.tracking champion
    uv run --group tracking python -m holidayops_core.evaluation.tracking compare \\
        --prefix evaluation/reports/model-comparison/ --split dev
"""

from __future__ import annotations

import argparse
import importlib
import os
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

from holidayops_core.evaluation.tracking_runs import (
    REPORTS,
    Context,
    TrackedRun,
    TrackingError,
    compare_table,
    discover,
)

MLFLOW_DIR = Path(".mlflow")
TRACKIO_DIR = Path(".trackio")
EXPERIMENT = "email-extraction-bench"
TRACKIO_PROJECT = "holidayops-email-extraction"
REGISTERED_MODEL = "email-extraction"
CHAMPION_ALIAS = "champion"
# The champion measured on dev + OOD under prompt .6 (final benchmark, model card).
CHAMPION_REPORT = REPORTS / "prompt-v6" / "qwen3-live" / "bench-llm.json"
CHAMPION_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
CHAMPION_SPLIT = "dev"
# Tools run isolated and pinned outside uv.lock (ADR 027): the full mlflow (UI, server) pulls
# matplotlib -> pillow and Trackio pulls orjson, both with unfixed advisories. The project lock
# holds only the mlflow-skinny client. tasks.ps1 and the Makefile carry the same pins (tested).
MLFLOW_UI_TOOL = "mlflow==3.19.0"  # uvx --from ... mlflow ui / server
OVERLAYS = {  # uv run --group tracking --with ...
    "trackio": "trackio==0.47.1",
    "huggingface_hub": "huggingface-hub==2.8.0",
}
IDENTITY_TAGS = ("report", "report_sha256", "model", "split")
CONFIG_KEYS = (
    "model",
    "model_digest",
    "prompt_version",
    "prompt_schema_fingerprint",
    "rules_sha256",
    "health_filter_sha256",
    "taxonomy_version",
    "dataset_version",
    "num_ctx",
    "temperature",
    "report",
    "code_commit",
)
# Set before mlflow, trackio or huggingface_hub is imported: nothing phones home.
QUIET_ENV = {
    "MLFLOW_DISABLE_TELEMETRY": "true",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
    "DO_NOT_TRACK": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "GRADIO_ANALYTICS_ENABLED": "False",
}

__all__ = ["TrackedRun", "TrackingError", "discover"]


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
        """The id of the run already logged for this report (path + content), model, split."""
        query = " and ".join(f"tags.{key} = '{run.tags[key]}'" for key in IDENTITY_TAGS)
        found = self.client.search_runs([self.experiment_id], filter_string=query, max_results=1)
        return found[0].info.run_id if found else None

    def log(self, run: TrackedRun) -> str:
        with self.mlflow.start_run(experiment_id=self.experiment_id, run_name=run.name) as active:
            self.mlflow.log_params(run.params)
            self.mlflow.log_metrics(run.metrics)
            self.mlflow.set_tags(run.tags)
            for artifact in run.artifacts:
                self.mlflow.log_artifact(str(self.base / artifact), artifact_path="report")
            return str(active.info.run_id)

    def register(self, run_id: str, run: TrackedRun, alias: str | None = None) -> str:
        """Register the run's model configuration as a version of ``email-extraction``."""
        config = {key: run.params.get(key, "unknown") for key in CONFIG_KEYS}
        with self.mlflow.start_run(run_id=run_id):
            self.mlflow.log_dict(config, "model-config/config.json")
        if not list(self.client.search_registered_models(f"name = '{REGISTERED_MODEL}'")):
            self.client.create_registered_model(
                REGISTERED_MODEL,
                description="Extraction configuration: Ollama model + prompt + rules versions.",
            )
        for version in self.client.search_model_versions(f"name = '{REGISTERED_MODEL}'"):
            if version.run_id == run_id:
                number = str(version.version)
                break
        else:
            tags = {"ollama_tag": run.model, "prompt_version": run.params["prompt_version"]}
            created = self.client.create_model_version(
                REGISTERED_MODEL, f"runs:/{run_id}/model-config", run_id=run_id, tags=tags
            )
            number = str(created.version)
        if alias is not None:
            self.client.set_registered_model_alias(REGISTERED_MODEL, alias, number)
        return number

    def rows(self, prefix: str, split: str) -> list[tuple[str, str, dict[str, float]]]:
        """(model, report, metrics) of the runs whose report path starts with ``prefix``."""
        query = f"tags.report LIKE '{prefix}%' and tags.split = '{split}'"
        found = self.client.search_runs([self.experiment_id], filter_string=query)
        rows = [(r.data.tags["model"], r.data.tags["report"], dict(r.data.metrics)) for r in found]
        return sorted(rows, key=lambda row: -row[2].get("field_accuracy", 0.0))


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
    chosen = [
        r
        for r in runs
        if r.report == report and r.model == CHAMPION_MODEL and r.split == CHAMPION_SPLIT
    ]
    if not chosen:
        raise TrackingError(f"no {CHAMPION_SPLIT} run for {CHAMPION_MODEL} in {report}")
    run_id = mlflow_sink.logged(chosen[0]) or mlflow_sink.log(chosen[0])
    return mlflow_sink.register(run_id, chosen[0], alias=CHAMPION_ALIAS)


def _import(name: str) -> ModuleType:
    try:
        return importlib.import_module(name)
    except ImportError as exc:  # optional group not installed
        overlay = f" --with {OVERLAYS[name]}" if name in OVERLAYS else ""
        hint = f"uv run --group tracking{overlay} python -m holidayops_core.evaluation.tracking ..."
        raise TrackingError(f"{name} is not installed; run: {hint}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m holidayops_core.evaluation.tracking")
    parser.add_argument("--reports", type=Path, default=REPORTS)
    parser.add_argument("--no-trackio", action="store_true", help="MLflow only")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync", help="log every benchmark report not logged yet (idempotent)")
    sub.add_parser("champion", help="register qwen3 (prompt .6) with the champion alias")
    compare = sub.add_parser("compare", help="Markdown table of logged runs, from MLflow")
    compare.add_argument("--prefix", required=True, help="report path prefix")
    compare.add_argument("--split", default="dev")
    compare.add_argument("--out", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    quiet_environment()
    sink = MlflowSink(_import("mlflow"))
    if args.command == "compare":
        table = compare_table(sink.rows(args.prefix, args.split))
        if args.out is not None:
            args.out.write_text(table, encoding="utf-8", newline="\n")
        print(table, end="")
        return 0
    runs = discover(args.reports, Context.load())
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
