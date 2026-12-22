"""Frozen evaluation datasets: committed JSON fixtures checked against a versioned manifest.

The benchmark loads its emails from these files and never regenerates them at run time, so a
change to the generator, a template or a lexicon cannot silently change a gold label or an
email text (it happened once: a rename shifted the generator's random stream, see the AI
validation log #53). The generator stays as a tool to write new data.

Each fixture's content hash is recorded in ``evaluation/datasets/manifest.json`` under a
dataset version. The hash is taken on the parsed JSON (canonical form), so line endings and
indentation do not count; any change to an id, a text, a gold value or a quote does.

To change a dataset on purpose: edit the fixture, bump ``DATASET_VERSION`` here and in the
manifest, record the new hashes (``python -m holidayops_core.synthetic manifest``), write the
reason in the manifest's ``history`` and re-run the benchmark.
"""

import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

from holidayops_core.synthetic.emails import GoldEmail, verify

DATASET_VERSION = "2026-12-22.1"
DATASETS = Path("evaluation/datasets")
MANIFEST_PATH = DATASETS / "manifest.json"
GENERATED_PATH = DATASETS / "generated_emails.json"
OOD_PATH = DATASETS / "ood_emails.json"
ADVERSARIAL_PATH = DATASETS / "adversarial_emails.json"
# Files under version control by this manifest (the hold-out is not: it stays unopened).
FIXTURES = {
    "generated": GENERATED_PATH,
    "ood": OOD_PATH,
    "adversarial": ADVERSARIAL_PATH,
}
GENERATED_SPLITS = ("dev", "validation", "test")


class FixtureChangedError(RuntimeError):
    """A fixture's content no longer matches the manifest of the current dataset version."""


def content_hash(path: Path) -> str:
    """SHA-256 of the canonical JSON of ``path`` (sorted keys, no whitespace)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return manifest


def check(name: str, path: Path, manifest_path: Path = MANIFEST_PATH) -> None:
    """Raise unless ``path`` hashes to the value the manifest records for ``name``."""
    manifest = read_manifest(manifest_path)
    if manifest["version"] != DATASET_VERSION:
        raise FixtureChangedError(
            f"manifest is at dataset version {manifest['version']}, code expects "
            f"{DATASET_VERSION}: bump both together"
        )
    expected = manifest["files"][name]["sha256"]
    actual = content_hash(path)
    if actual != expected:
        raise FixtureChangedError(
            f"{path} changed (sha256 {actual[:12]}…, manifest {expected[:12]}…) without a "
            f"dataset version bump; see holidayops_core.synthetic.fixtures"
        )


def _load(path: Path) -> list[GoldEmail]:
    emails = [GoldEmail(**raw) for raw in json.loads(path.read_text(encoding="utf-8"))]
    for email in emails:
        verify(email)
    return emails


@cache
def generated() -> tuple[GoldEmail, ...]:
    """The 240 template emails (dev / validation / test), as frozen in the fixture."""
    check("generated", GENERATED_PATH)
    return tuple(_load(GENERATED_PATH))


def generated_split(split: str) -> list[GoldEmail]:
    if split not in GENERATED_SPLITS:
        raise ValueError(f"unknown split {split!r}; expected one of {GENERATED_SPLITS}")
    return [e for e in generated() if e.split == split]


def manifest_entry(paths: dict[str, Path] = FIXTURES) -> dict[str, dict[str, Any]]:
    """The ``files`` block of a manifest for the fixtures as they are on disk."""
    out: dict[str, dict[str, Any]] = {}
    for name, path in paths.items():
        emails = json.loads(path.read_text(encoding="utf-8"))
        out[name] = {"path": path.as_posix(), "emails": len(emails), "sha256": content_hash(path)}
    return out
