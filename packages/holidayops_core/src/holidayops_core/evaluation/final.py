"""Final benchmark report: confidence intervals, error types, calibration plot, error examples.

Built offline from the cassettes (``python -m holidayops_core.evaluation --offline final``),
so it adds no model run. Synthetic splits only: their texts are fictional, so error examples
may quote them.

* 95 % confidence intervals: percentile bootstrap over emails (2,000 resamples, fixed seed).
  An email is the unit, because its fields are not independent.
* Error types per field: *omission* (gold value, nothing predicted), *hallucination* (no
  gold value, something predicted), *wrong value* (both present, different), *failed* (no
  valid answer at all).
* Calibration: accuracy of the present predicted fields per confidence bucket, as a table
  and an SVG plot (no plotting dependency).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from random import Random
from typing import Any

from holidayops_core.evaluation.bench import ModelRun
from holidayops_core.evaluation.metrics import CONFIDENCE_BUCKETS, EmailScore, values_match
from holidayops_core.extraction.extractor import ExtractionOutcome
from holidayops_core.extraction.schema import FIELD_NAMES
from holidayops_core.synthetic.emails import GoldEmail

RESAMPLES = 2000
SEED = 7
ERROR_KINDS = ("omission", "hallucination", "wrong", "failed")


def bootstrap_ci(
    pairs: Sequence[tuple[int, int]], resamples: int = RESAMPLES, seed: int = SEED
) -> tuple[float, float] | None:
    """95 % percentile interval of sum(hits)/sum(total), resampling the (hits, total) pairs."""
    pairs = [p for p in pairs if p[1]]
    if not pairs:
        return None
    rng = Random(seed)  # noqa: S311 - reproducible resampling, not security
    n = len(pairs)
    stats = []
    for _ in range(resamples):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        stats.append(sum(h for h, _ in sample) / sum(t for _, t in sample))
    stats.sort()
    return stats[int(0.025 * resamples)], stats[min(resamples - 1, int(0.975 * resamples))]


def ratio(pairs: Sequence[tuple[int, int]]) -> float | None:
    total = sum(t for _, t in pairs)
    return sum(h for h, _ in pairs) / total if total else None


def error_kind(name: str, predicted: Any, gold: Any, failed: bool) -> str | None:
    """None when correct, else one of ERROR_KINDS."""
    if failed:
        return "failed"
    if values_match(name, predicted, gold):
        return None
    if gold is None:
        return "hallucination"
    if predicted is None:
        return "omission"
    return "wrong"


@dataclass(frozen=True)
class FieldError:
    email_id: str
    language: str
    field: str
    kind: str
    gold: Any
    predicted: Any
    quote: str | None


def field_errors(gold: GoldEmail, outcome: ExtractionOutcome) -> list[FieldError]:
    result = outcome.result
    out = []
    for name in FIELD_NAMES:
        predicted = result.value(name) if result.ok else None
        kind = error_kind(name, predicted, gold.fields[name]["value"], not result.ok)
        if kind:
            quote = result.field(name).quote if result.ok else None
            out.append(
                FieldError(gold.id, gold.language, name, kind, gold.fields[name]["value"],
                           predicted, quote)
            )  # fmt: skip
    return out


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}"


def _ci_text(pairs: Sequence[tuple[int, int]]) -> str:
    ci = bootstrap_ci(pairs)
    if ci is None:
        return "n/a"
    return f"{_pct(ratio(pairs))} [{_pct(ci[0])}, {_pct(ci[1])}]"


def _field_pairs(scores: Sequence[EmailScore], name: str | None = None) -> list[tuple[int, int]]:
    names = FIELD_NAMES if name is None else (name,)
    return [(sum(s.fields[n] for n in names), len(names)) for s in scores]


def calibration_rows(scores: Sequence[EmailScore]) -> list[dict[str, Any]]:
    rows = []
    for label, low, high in CONFIDENCE_BUCKETS:
        hits = [
            int(s.fields[n])
            for s in scores
            for n, conf in s.confidences.items()
            if conf is not None and low <= conf < high
        ]
        rows.append({"bucket": label, "low": low, "high": min(high, 1.0), "fields": len(hits),
                     "accuracy": sum(hits) / len(hits) if hits else None})  # fmt: skip
    return rows


_COLOURS = ("#2a6fdb", "#d9822b", "#3a9b5c", "#9b3a8a")


def calibration_svg(rows_by_model: Mapping[str, Sequence[Mapping[str, Any]]]) -> str:
    """Reliability diagram: bucket midpoint (x) against observed accuracy (y), one series per
    model, the diagonal for perfect calibration, point labels with the field counts."""
    w, h, pad = 520, 400, 60

    def x(v: float) -> float:
        return pad + v * (w - 2 * pad)

    def y(v: float) -> float:
        return h - pad - v * (h - 2 * pad)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" font-family="sans-serif" font-size="12">',
        "<title>Confidence calibration of present predicted fields</title>",
        f'<rect width="{w}" height="{h}" fill="white"/>',
        f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(1)}" y2="{y(1)}" stroke="#999" '
        'stroke-dasharray="4 4"/>',
        f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(1)}" y2="{y(0)}" stroke="#333"/>',
        f'<line x1="{x(0)}" y1="{y(0)}" x2="{x(0)}" y2="{y(1)}" stroke="#333"/>',
    ]
    for t in (0.0, 0.25, 0.5, 0.75, 1.0):
        parts.append(f'<text x="{x(t)}" y="{y(0) + 18}" text-anchor="middle">{t:g}</text>')
        parts.append(f'<text x="{x(0) - 8}" y="{y(t) + 4}" text-anchor="end">{t:g}</text>')
    parts += [
        f'<text x="{w / 2}" y="{h - 15}" text-anchor="middle">confidence (bucket midpoint)</text>',
        f'<text x="18" y="{h / 2}" text-anchor="middle" transform="rotate(-90 18 {h / 2})">'
        "observed accuracy</text>",
    ]
    for i, (model, rows) in enumerate(rows_by_model.items()):
        colour = _COLOURS[i % len(_COLOURS)]
        points = [
            ((r["low"] + r["high"]) / 2, r["accuracy"], r["fields"])
            for r in rows
            if r["accuracy"] is not None
        ]
        if len(points) > 1:
            path = " ".join(f"{x(px):.1f},{y(py):.1f}" for px, py, _ in points)
            parts.append(f'<polyline points="{path}" fill="none" stroke="{colour}"/>')
        for px, py, n in points:
            parts.append(f'<circle cx="{x(px):.1f}" cy="{y(py):.1f}" r="4" fill="{colour}"/>')
            parts.append(
                f'<text x="{x(px) + 6:.1f}" y="{y(py) - 6 - 12 * i:.1f}" fill="{colour}">'
                f"n={n}</text>"
            )
        parts.append(
            f'<text x="{x(0) + 10}" y="{pad - 30 + 14 * i}" fill="{colour}">{_esc(model)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cell(value: Any) -> str:
    text = "∅" if value is None else str(value)
    text = text.replace("|", "\\|").replace("\n", " ")
    return text if len(text) <= 60 else text[:57] + "..."


def error_counts(errors: Sequence[FieldError]) -> dict[str, dict[str, int]]:
    out = {n: dict.fromkeys(ERROR_KINDS, 0) for n in FIELD_NAMES}
    for e in errors:
        out[e.field][e.kind] += 1
    return out


def _report_header(winner: str | None) -> list[str]:
    return [
        "# Final benchmark report",
        "",
        f"Selected model: `{winner}` (fixed rule: failure rate, health recall, field "
        "accuracy, then speed; ADR 007)."
        if winner
        else "No model met the selection rule.",
        "",
        "Percentages with a 95 % bootstrap interval over emails "
        f"({RESAMPLES} resamples, seed {SEED}). Synthetic and hand-written emails only; the "
        "external sets are reported separately.",
        "",
    ]


def _model_header(first: str, runs: Sequence[ModelRun]) -> list[str]:
    return [
        f"| {first} | " + " | ".join(f"`{r.model}`" for r in runs) + " |",
        "|---|" + "---|" * len(runs),
    ]


def _split_tables(
    split: str, split_golds: Sequence[GoldEmail], runs: Sequence[ModelRun]
) -> list[str]:
    """Headline, per-field and per-language tables of one split."""
    lines = [f"## Split `{split}` ({len(split_golds)} emails)", ""]
    lines += [
        "| model | field accuracy | health recall | allergy recall | failure rate |",
        "|---|---|---|---|---|",
    ]
    for run in runs:
        scores = run.scores[split]
        health = [(s.health_found, s.health_gold) for s in scores]
        allergy = [(s.allergy_found, s.allergy_gold) for s in scores]
        failed = [(int(s.failed), 1) for s in scores]
        lines.append(
            f"| `{run.model}` | {_ci_text(_field_pairs(scores))} | {_ci_text(health)} "
            f"| {_ci_text(allergy)} | {_ci_text(failed)} |"
        )
    lines += ["", "### Per field", "", *_model_header("field", runs)]
    for name in FIELD_NAMES:
        cells = [_ci_text(_field_pairs(r.scores[split], name)) for r in runs]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    lines += ["", "### Per language", "", *_model_header("language", runs)]
    for lang in sorted({g.language for g in split_golds}):
        cells = [
            _ci_text(_field_pairs([s for s in r.scores[split] if s.language == lang])) for r in runs
        ]
        lines.append(f"| {lang} | " + " | ".join(cells) + " |")
    lines.append("")
    return lines


def _split_data(scores: Sequence[EmailScore], counts: dict[str, dict[str, int]]) -> dict[str, Any]:
    return {
        "field_accuracy": ratio(_field_pairs(scores)),
        "field_accuracy_ci": bootstrap_ci(_field_pairs(scores)),
        "per_field": {
            n: {
                "accuracy": ratio(_field_pairs(scores, n)),
                "ci": bootstrap_ci(_field_pairs(scores, n)),
            }
            for n in FIELD_NAMES
        },
        "health_recall_ci": bootstrap_ci([(s.health_found, s.health_gold) for s in scores]),
        "errors": counts,
        "health_omissions": sum(s.health_gold - s.health_found for s in scores),
        "health_false_positives": sum(s.health_false_positives for s in scores),
    }


def _error_table(model: str, counts: dict[str, dict[str, int]], entry: dict[str, Any]) -> list[str]:
    lines = [
        f"### Omission vs hallucination: `{model}`",
        "",
        "| field | omission | hallucination | wrong value | failed |",
        "|---|---|---|---|---|",
    ]
    for name in FIELD_NAMES:
        c = counts[name]
        lines.append(
            f"| {name} | {c['omission']} | {c['hallucination']} | {c['wrong']} | {c['failed']} |"
        )
    return [
        *lines,
        f"| health items | {entry['health_omissions']} | "
        f"{entry['health_false_positives']} | - | - |",
        "",
    ]


def _error_examples(model: str, errors: Sequence[FieldError], examples: int) -> list[str]:
    lines = [
        f"### Error examples: `{model}` (first {examples} per field and type)",
        "",
        "| email | field | type | gold | predicted | quote |",
        "|---|---|---|---|---|---|",
    ]
    shown: dict[tuple[str, str], int] = {}
    for e in errors:
        k = (e.field, e.kind)
        if e.kind == "failed" or shown.get(k, 0) >= examples:
            continue
        shown[k] = shown.get(k, 0) + 1
        lines.append(
            f"| {e.email_id} | {e.field} | {e.kind} | {_cell(e.gold)} "
            f"| {_cell(e.predicted)} | {_cell(e.quote)} |"
        )
    lines.append("")
    return lines


def _model_errors(
    run: ModelRun,
    split: str,
    split_golds: Sequence[GoldEmail],
    data: dict[str, Any],
    show_examples: int,
) -> list[str]:
    """Error counts of one run on one split: recorded in ``data``, rendered as tables."""
    errors = [
        e for g, o in zip(split_golds, run.outcomes[split], strict=True) for e in field_errors(g, o)
    ]
    counts = error_counts(errors)
    entry = data["models"].setdefault(run.model, {}).setdefault(split, {})
    entry.update(_split_data(run.scores[split], counts))
    lines = _error_table(run.model, counts, entry)
    if show_examples:
        lines += _error_examples(run.model, errors, show_examples)
    return lines


def _calibration_section(
    runs: Sequence[ModelRun], golds: Mapping[str, Sequence[GoldEmail]], data: dict[str, Any]
) -> list[str]:
    lines = ["## Calibration (all splits above, present predicted fields)", ""]
    rows_by_model = {
        r.model: calibration_rows([s for split in golds for s in r.scores[split]]) for r in runs
    }
    lines += [
        "| bucket | " + " | ".join(f"`{m}`" for m in rows_by_model) + " |",
        "|---|" + "---|" * len(rows_by_model),
    ]
    for i, (label, _, _) in enumerate(CONFIDENCE_BUCKETS):
        cells = [
            f"{_pct(rows[i]['accuracy'])} (n={rows[i]['fields']})"
            for rows in rows_by_model.values()
        ]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines += ["", "![Calibration plot](calibration.svg)", ""]
    data["calibration"] = rows_by_model
    return lines


def final_report(
    runs: Sequence[ModelRun],
    golds: Mapping[str, Sequence[GoldEmail]],
    winner: str | None,
    examples: int = 3,
) -> tuple[str, dict[str, Any]]:
    """Markdown report and its JSON data, for every run on every split in ``golds``."""
    data: dict[str, Any] = {"resamples": RESAMPLES, "seed": SEED, "winner": winner, "models": {}}
    lines = _report_header(winner)
    for split, split_golds in golds.items():
        lines += _split_tables(split, split_golds, runs)
        for run in runs:
            show = examples if run.model == winner else 0
            lines += _model_errors(run, split, split_golds, data, show)
    lines += _calibration_section(runs, golds, data)
    return "\n".join(lines), data
