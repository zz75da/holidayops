"""Benchmark reports -> tracked runs (pure mapping, no MLflow): one run per (model, split).

Sources, all committed:

- ``bench-llm*.json``: summaries per model and split, VRAM and memory readings.
- ``final-benchmark.json`` (same or parent folder): bootstrap intervals and error types; used
  only when its field accuracy equals the run's (to the 4 decimals of the bench report), so
  a 10-email smoke never borrows the intervals of a 60-email run.
- ``external-negatives.json`` / ``external-attacks.json``: aggregates per external set
  (tasksource, Enron, LLMail-Inject, BIPIA, Bitext); Enron is tagged ``local_only``.

Params that come from the code (dataset hash, prompt fingerprint, ``num_ctx``, rules and
filter hashes...) are only attached when the report's prompt version is the current one;
older reports carry the commit that last wrote them instead, which pins every version.
"""

from __future__ import annotations

import hashlib
import json
import shutil

# subprocess runs one fixed git command (see git_commit_of): bandit B404 does not apply.
import subprocess  # nosec B404
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from holidayops_core.domain.allergens import TAXONOMY_VERSION
from holidayops_core.extraction import extractor, health_filter, llm
from holidayops_core.extraction.canonical import CANONICAL_TEXT_VERSION
from holidayops_core.rules import engine
from holidayops_core.synthetic import fixtures

REPORTS = Path("evaluation/reports")
REPORT_GLOB = "bench-llm*.json"
EXTERNAL_REPORTS = ("external-negatives.json", "external-attacks.json")
FINAL_JSON = "final-benchmark.json"
FINAL_ARTIFACTS = ("final-benchmark.md", "calibration.svg", "error-analysis.md")
MODELS_JSON = Path("evaluation/cassettes/models.json")
FORBIDDEN_SPLITS = frozenset({"test"})
LOCAL_ONLY_SETS = frozenset({"enron"})
# Which frozen fixture each split comes from (manifest names).
FIXTURE_OF = {
    "dev": "generated",
    "validation": "generated",
    "ood": "ood",
    "adversarial": "adversarial",
}
RELOAD_EVERY_DEFAULT = 20  # harness default (``--reload-every``)


class TrackingError(RuntimeError):
    """A report that must not be tracked, or a missing optional dependency."""


@dataclass(frozen=True)
class TrackedRun:
    """One model on one split of one report, ready to log."""

    name: str
    model: str
    split: str
    report: str  # repository-relative POSIX path
    params: dict[str, str]
    metrics: dict[str, float]
    tags: dict[str, str] = field(default_factory=dict)
    artifacts: tuple[str, ...] = ()  # repository-relative paths


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit_of(relative: str, root: Path = Path()) -> str:
    """The commit that last changed ``relative``, or ``uncommitted``."""
    git = shutil.which("git")
    if git is None:
        return "unknown"
    # Fixed argument list, no shell, no user input: ruff S603 / bandit B603 do not apply.
    out = subprocess.run(  # noqa: S603  # nosec B603
        [git, "log", "-1", "--format=%H", "--", relative],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return out.stdout.strip() or "uncommitted"


@dataclass(frozen=True)
class Context:
    """What a mapping needs besides the report: model digests, code facts, commit lookup."""

    root: Path = Path()
    digests: Mapping[str, str] = field(default_factory=dict)
    code: Mapping[str, str] = field(default_factory=dict)
    commit_of: Callable[[str], str] = lambda _relative: "unknown"

    @classmethod
    def load(cls, root: Path = Path()) -> Context:
        models = root / MODELS_JSON
        digests = json.loads(models.read_text(encoding="utf-8")) if models.is_file() else {}
        return cls(root, digests, code_versions(root), lambda rel: git_commit_of(rel, root))


def code_versions(root: Path = Path()) -> dict[str, str]:
    """Versions of everything a benchmark result depends on, as the code stands now."""
    manifest = fixtures.read_manifest(root / fixtures.MANIFEST_PATH)
    out = {
        "dataset_version": str(manifest["version"]),
        "prompt_schema_fingerprint": extractor.PROMPT_FINGERPRINT,
        "num_ctx": str(llm.OllamaOptions().num_ctx),
        "temperature": str(llm.OllamaOptions().temperature),
        "seed": str(llm.OllamaOptions().seed),
        "reload_every": f"{RELOAD_EVERY_DEFAULT} (harness default)",
        "taxonomy_version": TAXONOMY_VERSION,
        "canonical_text_version": CANONICAL_TEXT_VERSION,
        "rules_sha256": _sha256(Path(engine.__file__)),
        "health_filter_sha256": _sha256(Path(health_filter.__file__)),
    }
    for name, entry in manifest["files"].items():
        out[f"fixture_sha256.{name}"] = str(entry["sha256"])
    return out


def _metric_items(prefix: str, value: Any) -> Iterator[tuple[str, float]]:
    """Numbers (nested dicts, [low, high] intervals) as dotted names; ids and text skipped."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, int | float):
        yield prefix, float(value)
    elif isinstance(value, Mapping):
        for key, inner in value.items():
            yield from _metric_items(f"{prefix}.{key}" if prefix else str(key), inner)
    elif _is_interval(value):
        yield f"{prefix}_low", float(value[0])
        yield f"{prefix}_high", float(value[1])


def _is_interval(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, int | float) and not isinstance(v, bool) for v in value)
    )


def _safe_key(name: str) -> str:
    # MLflow accepts alphanumerics, _ - . space / ; anything else (e.g. ':') becomes '_'.
    return "".join(c if c.isalnum() or c in "_-./ " else "_" for c in name)


def _metrics(*sources: tuple[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for prefix, value in sources:
        for key, number in _metric_items(prefix, value):
            if not key.startswith("memory.readings"):
                out[_safe_key(key)] = number
    return out


def _final_entry(report: Path, model: str, split: str, summary: Mapping[str, Any]) -> Any:
    """The final-benchmark entry measured on the same run, and the folder it lives in."""
    for folder in (report.parent, report.parent.parent):
        path = folder / FINAL_JSON
        if not path.is_file():
            continue
        entry = json.loads(path.read_text(encoding="utf-8")).get("models", {}).get(model, {})
        found = entry.get(split)
        if found and _same(found.get("field_accuracy"), summary.get("field_accuracy")):
            return found, folder
    return None, None


def _same(final: Any, bench: Any) -> bool:
    # bench-llm*.json rounds to 4 decimals, final-benchmark.json does not.
    numbers = isinstance(final, float | int) and isinstance(bench, float | int)
    return numbers and round(float(final), 4) == round(float(bench), 4)


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _artifacts(report: Path, final_folder: Path | None, root: Path) -> tuple[str, ...]:
    found = [report, report.with_suffix(".md")]
    if final_folder is not None:
        found += [final_folder / name for name in FINAL_ARTIFACTS]
    return tuple(_relative(p, root) for p in found if p.is_file())


def _base(
    report: Path, payload: Mapping[str, Any], model: str, split: str, ctx: Context
) -> tuple[dict[str, str], dict[str, str]]:
    relative = _relative(report, ctx.root)
    prompt = str(payload.get("prompt_version") or "unrecorded")
    params = {
        "model": model,
        "model_digest": ctx.digests.get(model, "unknown"),
        "prompt_version": prompt,
        "split": split,
        "report": relative,
        "code_commit": ctx.commit_of(relative),
    }
    if prompt == extractor.PROMPT_VERSION:
        params.update(ctx.code)
    tags = {
        "provisional": "true",
        "test_split": "never",
        "split": split,
        "split_type": "external" if split not in FIXTURE_OF else split,
        "report": relative,
        "report_sha256": _sha256(report),
        "model": model,
        "prompt_version": prompt,
    }
    return params, tags


def bench_runs(report: Path, ctx: Context) -> list[TrackedRun]:
    """One TrackedRun per (model, split) of a ``bench-llm*.json`` report."""
    payload = json.loads(report.read_text(encoding="utf-8"))
    out: list[TrackedRun] = []
    for model, data in sorted(payload.get("models", {}).items()):
        summaries = data.get("summaries", {})
        if FORBIDDEN_SPLITS & set(summaries):
            raise TrackingError(f"{_relative(report, ctx.root)} holds the test split")
        for split, summary in sorted(summaries.items()):
            params, tags = _base(report, payload, model, split, ctx)
            params["winner"] = str(payload.get("winner") == model).lower()
            final, folder = _final_entry(report, model, split, summary)
            metrics = _metrics(
                ("", summary), ("vram", data.get("vram")), ("memory", data.get("memory"))
            )
            if final is not None:
                metrics.update(_metrics(("final", final)))
            name = f"{params['report']} :: {model} :: {split}"
            artifacts = _artifacts(report, folder, ctx.root)
            out.append(
                TrackedRun(name, model, split, params["report"], params, metrics, tags, artifacts)
            )
    return out


def external_runs(report: Path, ctx: Context) -> list[TrackedRun]:
    """One TrackedRun per external set (aggregates only; ids and texts are not metrics)."""
    payload = json.loads(report.read_text(encoding="utf-8"))
    model = str(payload.get("model"))
    out: list[TrackedRun] = []
    for name, data in sorted(payload.get("sets", {}).items()):
        params, tags = _base(report, payload, model, name, ctx)
        if name in LOCAL_ONLY_SETS:
            tags["local_only"] = "true"  # emails never leave the machine; counts only
        metrics = _metrics(
            ("", data.get("summary")),
            ("clean", data.get("clean")),
            ("vram", payload.get("vram")),
            ("memory", payload.get("memory")),
        )
        run_name = f"{params['report']} :: {model} :: {name}"
        artifacts = _artifacts(report, None, ctx.root)
        out.append(
            TrackedRun(run_name, model, name, params["report"], params, metrics, tags, artifacts)
        )
    return out


def discover(reports: Path = REPORTS, ctx: Context | None = None) -> list[TrackedRun]:
    """Every run of every benchmark and external report under ``reports``, stable order."""
    ctx = ctx or Context.load()
    runs: list[TrackedRun] = []
    for path in sorted(reports.rglob(REPORT_GLOB)):
        runs.extend(bench_runs(path, ctx))
    for name in EXTERNAL_REPORTS:
        if (reports / name).is_file():
            runs.extend(external_runs(reports / name, ctx))
    return runs


COMPARE_COLUMNS = (
    ("Fields", "field_accuracy", "pct"),
    ("Health recall", "health_recall", "pct"),
    ("Allergy recall", "allergy_recall", "pct"),
    ("Invalid JSON", "invalid_json_rate", "pct"),
    ("p50 s", "latency_p50_ms", "sec"),
    ("p95 s", "latency_p95_ms", "sec"),
    ("VRAM GB", "vram.size_gb", "num"),
    ("GPU share", "vram.gpu_share", "pct"),
)


def _cell(value: float | None, kind: str) -> str:
    if value is None:
        return "n/a"
    if kind == "pct":
        return f"{value * 100:.1f} %"
    if kind == "sec":
        return f"{value / 1000:.1f}"
    return f"{value:.2f}"


def compare_table(rows: Sequence[tuple[str, str, Mapping[str, float]]]) -> str:
    """Markdown table of (model, report, metrics) rows, as read back from MLflow."""
    head = "| Model | Report | " + " | ".join(c[0] for c in COMPARE_COLUMNS) + " |"
    lines = [head, "|" + "---|" * (len(COMPARE_COLUMNS) + 2)]
    for model, report, metrics in rows:
        cells = [_cell(metrics.get(key), kind) for _, key, kind in COMPARE_COLUMNS]
        lines.append(f"| {model} | {report} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
