"""Publish the Trackio dashboard and the synthetic evaluation dataset to Hugging Face.

The owner runs the real publish; ``--dry-run`` builds and checks everything and sends nothing.
Both commands refuse to start without ``HF_TOKEN``. ``HF_TOKEN``, ``HF_TRACKIO_SPACE`` and
``HF_DATASET_REPO`` are read from the env file only (``.env`` by default), never from the
command line, and the token is never printed or logged.

The dataset holds the synthetic dev and validation splits, the hand-written OOD set and the
adversarial set. It never holds the test split (kept unseen), the adversarial hold-out (kept
unopened) or any external set (tasksource, LLMail-Inject, BIPIA, Bitext, and the Enron sample,
which stays on this machine). See ADR 027.

    uv run --group tracking python -m holidayops_core.evaluation.hf_publish dashboard --dry-run
    uv run --group tracking python -m holidayops_core.evaluation.hf_publish eval-dataset --dry-run
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from holidayops_core.evaluation import tracking
from holidayops_core.synthetic import fixtures

ENV_FILE = Path(".env")
ENV_KEYS = ("HF_TOKEN", "HF_TRACKIO_SPACE", "HF_DATASET_REPO")
STAGING = Path(".hf-staging/eval-dataset")
# Generated splits that may leave the repository; "test" never does.
PUBLISHED_SPLITS = ("dev", "validation")
EXTRA_SETS = {"ood": fixtures.OOD_PATH, "adversarial": fixtures.ADVERSARIAL_PATH}
# Path fragments that must never reach a published dataset.
FORBIDDEN = ("holdout", "external", "enron", "cassettes")


class PublishError(RuntimeError):
    """A refused publish: missing settings, or data that must not leave the machine."""


@dataclass(frozen=True)
class Settings:
    token: str
    trackio_space: str
    dataset_repo: str

    def __repr__(self) -> str:  # the token never reaches a log or a traceback
        return (
            f"Settings(token=***, trackio_space={self.trackio_space!r}, "
            f"dataset_repo={self.dataset_repo!r})"
        )


def read_env_file(path: Path) -> dict[str, str]:
    """``KEY=value`` lines of ``path`` for the HF keys only; comments and others ignored."""
    if not path.is_file():
        raise PublishError(f"{path} not found: create it with .\\tasks.ps1 init-env")
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        if key in ENV_KEYS:
            out[key] = value.strip().strip("'\"")
    return out


def settings(path: Path, needs: str) -> Settings:
    """Settings from the env file; refuse without the token or the target named by ``needs``."""
    values = read_env_file(path)
    if not values.get("HF_TOKEN"):
        raise PublishError(f"HF_TOKEN is not set in {path}: refusing to publish")
    if not values.get(needs):
        raise PublishError(f"{needs} is not set in {path}: refusing to publish")
    return Settings(
        values["HF_TOKEN"], values.get("HF_TRACKIO_SPACE", ""), values.get("HF_DATASET_REPO", "")
    )


def _rows(path: Path, splits: Sequence[str] | None = None) -> list[dict[str, Any]]:
    if any(part in path.as_posix().lower() for part in FORBIDDEN):
        raise PublishError(f"{path} must never be published")
    rows: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in rows if splits is None or r["split"] in splits]


def dataset_files() -> dict[str, list[dict[str, Any]]]:
    """Rows per published split, from the frozen fixtures (checked against the manifest)."""
    fixtures.check("generated", fixtures.GENERATED_PATH)
    generated = _rows(fixtures.GENERATED_PATH, PUBLISHED_SPLITS)
    out = {s: [r for r in generated if r["split"] == s] for s in PUBLISHED_SPLITS}
    for name, path in EXTRA_SETS.items():
        fixtures.check(name, path)
        out[name] = _rows(path)
    if any(r.get("split") == "test" for rows in out.values() for r in rows):
        raise PublishError("the test split must never be published")
    return out


def dataset_card(files: Mapping[str, list[dict[str, Any]]]) -> str:
    counts = "\n".join(f"| {name} | {len(rows)} |" for name, rows in files.items())
    configs = "\n".join(f"  - split: {name}\n    path: data/{name}.jsonl" for name in files)
    return f"""---
language: [en, fr, de]
pretty_name: HolidayOps synthetic booking emails (evaluation)
license: other
tags: [synthetic, information-extraction, evaluation]
configs:
- config_name: default
  data_files:
{configs}
---

# HolidayOps synthetic booking emails

Synthetic emails sent to a fictional resort operator, with gold field values and exact quotes.
Every name, address and booking is invented; no real person or email is included.

| Split | Emails |
|---|---|
{counts}

Dataset version {fixtures.DATASET_VERSION}. Not included: the test split (kept unseen), the
adversarial hold-out and every external set. Allergies in the `health` field are synthetic
health data, kept to test that the pipeline routes them to a human. Licence: chosen by the
owner before the first publish.
"""


def stage(out: Path = STAGING) -> list[Path]:
    """Write the dataset folder that would be uploaded; return its files."""
    files = dataset_files()
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    written = []
    for name, rows in files.items():
        path = out / "data" / f"{name}.jsonl"
        lines = (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        written.append(path)
    readme = out / "README.md"
    readme.write_text(dataset_card(files), encoding="utf-8", newline="\n")
    return [readme, *written]


def publish_dataset(
    config: Settings, dry_run: bool, hub: Callable[[], Any], out: Path = STAGING
) -> str:
    files = stage(out)
    listing = ", ".join(p.relative_to(out).as_posix() for p in files)
    if dry_run:
        return f"dry run: would upload {listing} to dataset {config.dataset_repo}"
    api = hub().HfApi(token=config.token)
    api.create_repo(config.dataset_repo, repo_type="dataset", private=True, exist_ok=True)
    api.upload_folder(
        folder_path=str(out),
        repo_id=config.dataset_repo,
        repo_type="dataset",
        commit_message=f"Evaluation dataset {fixtures.DATASET_VERSION}",
    )
    return f"uploaded {listing} to dataset {config.dataset_repo} (private)"


def publish_dashboard(
    config: Settings, dry_run: bool, trackio_module: Callable[[], Any], base: Path = Path()
) -> str:
    store = base / tracking.TRACKIO_DIR / f"{tracking.TRACKIO_PROJECT}.db"
    if not store.is_file():
        raise PublishError(f"{store} not found: run the tracking sync first")
    if dry_run:
        return f"dry run: would sync {tracking.TRACKIO_PROJECT} to Space {config.trackio_space}"
    os.environ["HF_TOKEN"] = config.token  # read by huggingface_hub; never printed
    url = trackio_module().sync(
        project=tracking.TRACKIO_PROJECT, space_id=config.trackio_space, private=True
    )
    return f"synced {tracking.TRACKIO_PROJECT} to {url} (private)"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m holidayops_core.evaluation.hf_publish")
    parser.add_argument("command", choices=("dashboard", "eval-dataset"))
    parser.add_argument("--dry-run", action="store_true", help="build and check, send nothing")
    parser.add_argument("--env-file", type=Path, default=ENV_FILE)
    args = parser.parse_args(argv)
    tracking.quiet_environment()
    try:
        if args.command == "dashboard":
            config = settings(args.env_file, "HF_TRACKIO_SPACE")
            message = publish_dashboard(
                config, args.dry_run, lambda: importlib.import_module("trackio")
            )
        else:
            config = settings(args.env_file, "HF_DATASET_REPO")
            message = publish_dataset(
                config, args.dry_run, lambda: importlib.import_module("huggingface_hub")
            )
    except PublishError as exc:
        print(f"REFUSED: {exc}")
        return 2
    print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
