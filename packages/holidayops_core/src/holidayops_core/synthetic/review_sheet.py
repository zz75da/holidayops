"""Manual review sheet: a stratified sample of emails with their labels, for a human to grade.

Written as UTF-8 with BOM so Excel on Windows shows accents correctly. One row per email;
labels are listed one per line as ``field: value  <- "quote"``.
"""

import csv
from collections.abc import Sequence
from pathlib import Path
from random import Random
from typing import Any

from holidayops_core.domain.enums import RequestCategory
from holidayops_core.extraction.lexicon import LANGUAGES
from holidayops_core.synthetic.emails import GoldEmail

GENERATOR = "generator"
OOD_SOURCE = "ood hand-written: NEEDS REVIEW"
COLUMNS = (
    "email_id",
    "source",
    "split",
    "language",
    "category",
    "tags",
    "email_text",
    "extracted_labels",
    "correct?",
    "comment",
)


def format_labels(fields: dict[str, dict[str, Any]], health: Sequence[dict[str, Any]]) -> str:
    lines = []
    for name, gold in fields.items():
        if gold.get("value") is None:
            lines.append(f"{name}: -")
        else:
            lines.append(f'{name}: {gold["value"]}  <- "{gold.get("quote")}"')
    if not health:
        lines.append("health: -")
    for item in health:
        who = item.get("traveller") or "?"
        lines.append(
            f"health: {item['kind']} / {item['label']} / {item['severity']} / {who}"
            f'  <- "{item.get("quote")}"'
        )
    return "\n".join(lines)


def sample(emails: Sequence[GoldEmail], n: int = 40, seed: int = 7) -> list[GoldEmail]:
    """``n`` emails balanced over languages, each language covering every category first."""
    rng = Random(seed)
    per_language = n // len(LANGUAGES)
    picked: list[GoldEmail] = []
    for lang in LANGUAGES:
        pool = [e for e in emails if e.language == lang]
        chosen: list[GoldEmail] = []
        for category in RequestCategory:
            matching = [e for e in pool if e.fields["category"]["value"] == category.value]
            if matching and len(chosen) < per_language:
                chosen.append(rng.choice(matching))
        rest = [e for e in pool if e not in chosen]
        chosen += rng.sample(rest, k=max(0, per_language - len(chosen)))
        picked += sorted(chosen, key=lambda e: e.id)
    return picked


def write(emails: Sequence[GoldEmail], path: Path, *, labels: Sequence[str] | None = None) -> Path:
    """One row per email; ``labels`` overrides the label text (e.g. a model's answers)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        writer.writerow(COLUMNS)
        for i, e in enumerate(emails):
            writer.writerow(
                (
                    e.id,
                    OOD_SOURCE if e.split == "ood" else GENERATOR,
                    e.split,
                    e.language,
                    e.fields["category"]["value"],
                    " ".join(e.tags),
                    e.source,
                    labels[i] if labels is not None else format_labels(e.fields, e.health),
                    "",
                    "",
                )
            )
    return path
