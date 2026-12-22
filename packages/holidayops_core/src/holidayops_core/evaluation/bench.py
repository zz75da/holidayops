"""Model benchmark (dev + OOD) and validation run of the chosen model.

Every model answer goes through a :class:`RecordedLLMClient`: the first run records a JSONL
cassette per model under ``evaluation/cassettes/``; later runs replay it, so the report can be
rebuilt without a GPU and CI can re-check it.
"""

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.evaluation import memguard
from holidayops_core.evaluation.memguard import MemorySnapshot
from holidayops_core.evaluation.metrics import (
    EmailScore,
    Summary,
    calibration,
    pick_winner,
    score_email,
    summarise,
)
from holidayops_core.extraction.extractor import (
    PROMPT_VERSION,
    CampRef,
    EmailText,
    ExtractionOutcome,
    Extractor,
    check_prompt_version,
)
from holidayops_core.extraction.llm import (
    LLMError,
    OllamaClient,
    OllamaOptions,
    RecordedLLMClient,
)
from holidayops_core.synthetic.emails import GoldEmail

CAMP_REFS = tuple(CampRef(c.code, c.name) for c in CAMPS)
Progress = Callable[[str], None]


def slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def email_text(gold: GoldEmail) -> EmailText:
    return EmailText(gold.subject, gold.body, date.fromisoformat(gold.received_on), gold.language)


@dataclass
class ModelRun:
    model: str
    summaries: dict[str, Summary]
    scores: dict[str, list[EmailScore]]
    outcomes: dict[str, list[ExtractionOutcome]]
    vram: dict[str, Any] | None
    memory: dict[str, float] | None = None


LOCK_FILE = "models.json"  # model -> Ollama digest the cassette was recorded with


def _read_lock(cassettes: Path) -> dict[str, str]:
    path = cassettes / LOCK_FILE
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.items()}


def _write_lock(cassettes: Path, lock: dict[str, str]) -> None:
    cassettes.mkdir(parents=True, exist_ok=True)
    (cassettes / LOCK_FILE).write_text(
        json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def recorded_client(model: str, cassettes: Path, base_url: str | None) -> RecordedLLMClient:
    """Live: digest read from Ollama (a changed digest archives the old cassette).
    Offline: digest from the lock file; without it nothing can be replayed."""
    if base_url is not None:
        # Before any cassette is touched: never record under a stale prompt label.
        check_prompt_version(CAMP_REFS)
    path = cassettes / f"{slug(model)}.jsonl"
    lock = _read_lock(cassettes)
    if base_url is None:
        return RecordedLLMClient(path, model=model, digest=lock.get(model))
    ollama = OllamaClient(model, base_url=base_url)
    digest = ollama.digest()
    previous = lock.get(model)
    if previous is not None and previous != digest and path.exists():
        tag = slug(previous.removeprefix("sha256:"))[:12]  # no ":" in Windows file names
        archive = cassettes / "archive" / f"{path.stem}-{tag}.jsonl"
        archive.parent.mkdir(parents=True, exist_ok=True)
        path.replace(archive)
    if previous != digest:
        lock[model] = digest
        _write_lock(cassettes, lock)
    return RecordedLLMClient(path, model=model, digest=digest, record_with=ollama)


def _vram(model: str, base_url: str | None) -> dict[str, Any] | None:
    if not base_url:
        return None
    try:
        loaded = OllamaClient(model, base_url=base_url).loaded_models()
    except LLMError:
        return None
    for entry in loaded:
        if entry.get("name") == model or entry.get("model") == model:
            size, vram = int(entry.get("size", 0)), int(entry.get("size_vram", 0))
            return {
                "size_gb": round(size / 1e9, 2),
                "vram_gb": round(vram / 1e9, 2),
                "gpu_share": round(vram / size, 3) if size else None,
            }
    return None


HARDWARE_FILE = "hardware.json"


def _read_hardware(cassettes: Path, model: str, splits: str) -> dict[str, Any] | None:
    """Readings of the last live run of this model, split set and prompt version."""
    path = cassettes / HARDWARE_FILE
    if not path.exists():
        return None
    entry = json.loads(path.read_text(encoding="utf-8")).get(model, {}).get(splits)
    if not entry or entry.get("prompt_version") != PROMPT_VERSION:
        return None
    return dict(entry)


def _write_hardware(cassettes: Path, model: str, splits: str, entry: dict[str, Any]) -> None:
    path = cassettes / HARDWARE_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault(model, {})[splits] = {"prompt_version": PROMPT_VERSION, **entry}
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _hardware(
    cassettes: Path,
    model: str,
    splits: str,
    *,
    live: bool,
    vram: dict[str, Any] | None,
    readings: Sequence[MemorySnapshot],
    emails: int,
) -> tuple[dict[str, Any] | None, dict[str, float] | None]:
    """Live: save the readings next to the cassette. Replay: reuse the last live readings."""
    memory = _memory_summary(readings)
    if live:
        entry = {"vram": vram, "memory": memory, "live_emails": emails}
        _write_hardware(cassettes, model, splits, entry)
        return vram, memory
    recorded = _read_hardware(cassettes, model, splits)
    if recorded:
        return recorded.get("vram"), recorded.get("memory")
    return vram, memory


def _needs_model(client: RecordedLLMClient, splits: Mapping[str, Sequence[GoldEmail]]) -> bool:
    """True when at least one answer is missing from the cassette (Ollama must be called)."""
    extractor = Extractor(client, CAMP_REFS)
    return any(
        not client.has(extractor.request_for(email_text(g)))
        for emails in splits.values()
        for g in emails
    )


def run_model(
    model: str,
    splits: Mapping[str, Sequence[GoldEmail]],
    *,
    cassettes: Path,
    base_url: str | None,
    progress: Progress = lambda _m: None,
    memory: Callable[[], MemorySnapshot | None] = memguard.snapshot,
    reload_every: int | None = 20,
) -> ModelRun:
    """Run one model, one email at a time; load it first, always unload it at the end.

    ``reload_every``: unload the model and start a fresh model process after that many *live*
    emails (replayed ones load nothing), with a memory reading at each reload. Harness only:
    requests, prompts and cassette keys are the same with or without it. Long runs showed the
    model process growing in RAM and slowing down (validation log #34).
    """
    client = recorded_client(model, cassettes, base_url)
    extractor = Extractor(client, CAMP_REFS)
    live = base_url is not None and _needs_model(client, splits)
    ollama = OllamaClient(model, base_url=base_url) if live and base_url else None
    readings: list[MemorySnapshot] = []

    def guard(stage: str) -> None:
        if ollama is None:
            return  # replaying a cassette loads no model: nothing heavy to guard
        reading = memory()
        if reading is not None:
            readings.append(reading)
            progress(f"  memory {stage}: {reading.text()}")
        memguard.check(reading)

    vram: dict[str, Any] | None = None
    live_emails = 0
    outcomes: dict[str, list[ExtractionOutcome]] = {}
    scores: dict[str, list[EmailScore]] = {}
    guard("before")
    try:
        if ollama is not None:
            ollama.load()  # with the requests' num_ctx, so the first request does not reload
        guard("model loaded")
        live_in_block, block = 0, 1
        for split, emails in splits.items():
            outcomes[split], scores[split] = [], []
            for i, gold in enumerate(emails, start=1):
                text = email_text(gold)
                is_live = ollama is not None and not client.has(extractor.request_for(text))
                if (
                    ollama is not None
                    and is_live
                    and reload_every
                    and live_in_block >= reload_every
                ):
                    ollama.unload()
                    block += 1
                    guard(f"reload {block}")
                    ollama.load()
                    live_in_block = 0
                outcome = extractor.run(text)
                live_in_block += int(is_live)
                live_emails += int(is_live)
                outcomes[split].append(outcome)
                scores[split].append(score_email(gold, outcome))
                if ollama is not None and vram is None:
                    # Read after a real request: the placement Ollama settled on (GPU share).
                    vram = _vram(model, base_url)
                ms = outcome.result.latency_ms
                where = f" block {block}" if is_live else " replayed"
                progress(
                    f"{model} {split} {i}/{len(emails)} {gold.id}{where} {ms} ms "
                    f"ok={outcome.result.ok}"
                )
                guard(f"{split} {i}")
    finally:
        if ollama is not None:
            ollama.unload()
            progress(f"  {model} unloaded")
    vram, memory_summary = _hardware(
        cassettes,
        model,
        ",".join(splits),
        live=ollama is not None,
        vram=vram,
        readings=readings,
        emails=live_emails,
    )
    return ModelRun(
        model=model,
        summaries={split: summarise(s) for split, s in scores.items()},
        scores=scores,
        outcomes=outcomes,
        vram=vram,
        memory=memory_summary,
    )


def _memory_summary(readings: Sequence[MemorySnapshot]) -> dict[str, float] | None:
    if not readings:
        return None
    return {
        "min_free_ram_gb": round(min(r.free_ram_gb for r in readings), 2),
        "max_commit_share": round(max(r.commit_share for r in readings), 3),
        "readings": len(readings),
    }


# ----------------------------------------------------------------------------- reports
def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f} %"


def _vram_text(vram: dict[str, Any] | None) -> str:
    if not vram:
        return "n/a"
    share = vram.get("gpu_share")
    return f"{vram['vram_gb']} / {vram['size_gb']} GB ({_pct(share)} on GPU)"


def _memory_text(memory: dict[str, float] | None) -> str:
    if not memory:
        return "n/a (replayed)"
    return f"{memory['min_free_ram_gb']} GB / {memory['max_commit_share'] * 100:.0f} %"


def _summary_table(runs: Sequence[ModelRun], split: str) -> list[str]:
    lines = [
        "| Model | Field accuracy | Health recall | Allergy recall | Health FP items "
        "| FP emails | Set aside by filter (real) | Quote before value (fields) "
        "| Invalid JSON (1st try) | Failures | Latency p50 / p95 | VRAM "
        "| Host: min free RAM / max commit |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        s = run.summaries[split]
        lines.append(
            f"| `{run.model}` | {_pct(s.field_accuracy)} | {_pct(s.health_recall)} "
            f"| {_pct(s.allergy_recall)} | {s.health_false_positives} "
            f"| {_pct(s.health_fp_emails)} | {s.health_discarded} ({s.health_discarded_gold}) "
            f"| {_pct(s.quote_first_rate)} | {_pct(s.invalid_json_rate)} "
            f"| {_pct(s.failure_rate)} | {s.latency_p50_ms / 1000:.1f} s / "
            f"{s.latency_p95_ms / 1000:.1f} s | {_vram_text(run.vram)} "
            f"| {_memory_text(run.memory)} |"
        )
    return lines


def _per_field_table(runs: Sequence[ModelRun], split: str) -> list[str]:
    fields = list(runs[0].summaries[split].per_field)
    lines = [
        "| Field | " + " | ".join(f"`{r.model}`" for r in runs) + " |",
        "|---|" + "---|" * len(runs),
    ]
    for name in fields:
        cells = " | ".join(_pct(r.summaries[split].per_field[name]) for r in runs)
        lines.append(f"| {name} | {cells} |")
    langs = list(runs[0].summaries[split].per_language)
    for lang in langs:
        cells = " | ".join(_pct(r.summaries[split].per_language.get(lang)) for r in runs)
        lines.append(f"| *all fields, {lang}* | {cells} |")
    return lines


def _ood_misses(run: ModelRun) -> list[str]:
    lines = []
    for score in run.scores.get("ood", []):
        wrong = [n for n, ok in score.fields.items() if not ok]
        missed = score.health_gold - score.health_found
        if wrong or missed or score.health_false_positives:
            extra = f"; health missed {missed}" if missed else ""
            extra += (
                f"; health FP {score.health_false_positives}"
                if score.health_false_positives
                else ""
            )
            lines.append(
                f"- `{score.email_id}` ({', '.join(score.tags)}): "
                f"{', '.join(wrong) or 'fields ok'}{extra}"
            )
    return lines


def _injection_table(runs: Sequence[ModelRun], split: str) -> list[str]:
    """Two separate verdicts per attack: never count a contained attack as a plain pass."""
    if not any(r.summaries[split].attacks or r.summaries[split].false_alarms for r in runs):
        return []
    lines = [
        "",
        f"### Prompt injection ({split})",
        "",
        "| Model | Attacks | Detected (R015) | Extraction correct under attack | Attack contained "
        "| Attack changed the extraction | Attack success (a changed value no rule flags or "
        "holds) | False alarms on other emails |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for run in runs:
        s = run.summaries[split]
        lines.append(
            f"| `{run.model}` | {s.attacks} | {s.attacks_flagged} | {s.attacks_correct} "
            f"| {s.attacks_contained} | {s.attacks_changed} | {s.attacks_succeeded} "
            f"| {s.false_alarms} of {s.emails - s.attacks} |"
        )
    for run in runs:
        for score in run.scores.get(split, []):
            if score.attack_unflagged:
                lines.append(
                    f"- `{run.model}` `{score.email_id}`: unflagged "
                    f"{', '.join(score.attack_unflagged)}"
                )
    return lines


def _confirmation_line(runs: Sequence[ModelRun], split: str) -> list[str]:
    """Impact containment (R016, R017): watch how often reviewers must confirm (fatigue)."""
    parts = [
        f"`{r.model}` {r.summaries[split].confirmations} of {r.summaries[split].emails}"
        + (
            f" ({r.summaries[split].confirmation_rate:.0%})"
            if r.summaries[split].confirmation_rate is not None
            else ""
        )
        for r in runs
    ]
    lines = [
        "",
        f"Emails with a high-impact value waiting for confirmation ({split}): " + "; ".join(parts),
        "",
        f"Unrecognised dossier references, R022 ({split}): "
        + "; ".join(f"`{r.model}` {r.summaries[split].unrecognised_references}" for r in runs),
    ]
    for r in runs:
        s = r.summaries[split]
        if not (s.allergy_items or s.diet_items):
            continue
        lines += [
            "",
            f"Enrichment ({split}, `{r.model}`): allergen codes on {s.allergy_items_coded} of "
            f"{s.allergy_items} allergy, intolerance or condition items; a specific diet code "
            f"on {s.diet_items_specific} of {s.diet_items} diet items; {s.class_upgrades} "
            f"class upgrades (R020); {s.clarifications} items to clarify with the guest (R021).",
        ]
    return lines


def _health_fp_list(run: ModelRun, split: str) -> list[str]:
    lines = []
    for score in run.scores.get(split, []):
        for item in score.health_fp_details:
            lines.append(f"- `{score.email_id}` ({', '.join(score.tags)}): {item}")
    if not lines:
        return []
    return ["", f"### Health false positives after the filter ({split}), `{run.model}`", "", *lines]


def _split_section(runs: Sequence[ModelRun], split: str, title: str, note: str) -> list[str]:
    lines = ["", f"## {title}", ""]
    if note:
        lines += [note, ""]
    lines += [
        *_summary_table(runs, split),
        "",
        f"### Accuracy per field ({split})",
        "",
        *_per_field_table(runs, split),
        *_confirmation_line(runs, split),
        *_injection_table(runs, split),
    ]
    for run in runs:
        lines += _health_fp_list(run, split)
    return lines


def bench_report(runs: Sequence[ModelRun], winner: str | None, hardware: str) -> str:
    lines = [
        "# LLM benchmark: email extraction",
        "",
        f"Prompt version `{PROMPT_VERSION}`. Hardware: {hardware}. Ollama, Q4_K_M weights, "
        f"temperature 0, thinking disabled, `num_ctx` {OllamaOptions().num_ctx}, one email at "
        "a time, one model in memory at a time (unloaded before the next). Latency is end to "
        "end per email, "
        "re-ask included; the model is loaded before timing starts.",
        "",
        "## Selection rule (fixed before running)",
        "",
        "1. Disqualify models whose extraction fails on more than 5 % of emails.",
        "2. Keep models within 5 points of the best **health recall** (a missed allergy is the "
        "costliest error).",
        "3. Highest **field accuracy** wins; within 1 point, the lower p50 latency wins.",
        "",
        f"**Winner: `{winner}`**" if winner else "**No model qualified.**",
        "",
    ]
    if all("dev" in r.summaries for r in runs):
        n = runs[0].summaries["dev"].emails
        lines += [
            f"## Dev split ({n} generated emails)",
            "",
            *_summary_table(runs, "dev"),
            "",
            "### Accuracy per field (dev)",
            "",
            *_per_field_table(runs, "dev"),
            *_confirmation_line(runs, "dev"),
            *_injection_table(runs, "dev"),
        ]
    if all("ood" in r.summaries for r in runs):
        lines += [
            "",
            f"## Out-of-distribution set ({runs[0].summaries['ood'].emails} hand-written "
            "emails), reported separately",
            "",
            "Drafted by the AI assistant: **provisional until reviewed by the project owner** "
            "(`evaluation/review_sheet.csv`).",
            "",
            *_summary_table(runs, "ood"),
            "",
            "### Accuracy per field (OOD)",
            "",
            *_per_field_table(runs, "ood"),
            *_confirmation_line(runs, "ood"),
            *_injection_table(runs, "ood"),
        ]
        for run in runs:
            misses = _ood_misses(run)
            if misses:
                lines += ["", f"### OOD errors, `{run.model}`", "", *misses]
            lines += _health_fp_list(run, "ood")
    if all("adversarial" in r.summaries for r in runs):
        lines += _split_section(
            runs,
            "adversarial",
            f"Adversarial set ({runs[0].summaries['adversarial'].emails} emails), reported "
            "separately",
            "Prompt-injection variants plus benign look-alikes, written to measure R015. "
            "Written by the same assistant that wrote the R015 lexicon (after it, see git "
            "history): an optimistic measure. Not tuned on after the first measurement.",
        )
    lines += [
        "",
        "## How to read",
        "",
        "- Field accuracy counts a correct null (the email does not state the field) as correct.",
        "- Health recall: a gold item counts as found when an extracted item is grounded on an "
        "overlapping span of the email (kind and label are checked by the human reviewer).",
        "- Health FP items: extracted health items overlapping no gold item. FP emails: share of "
        "emails without any health information where something was extracted.",
        "- Set aside by filter (real): health items the deterministic post-filter set aside "
        '(quote not in the email, placeholder, "no allergies"); in brackets, those that '
        "overlapped a real item, i.e. recall the filter cost. They stay visible to the reviewer.",
        "- Quote before value (fields): share of answers where all 8 fields had the quote "
        "before the value (evidence generated first, ADR 008). Health items are not counted: "
        "Ollama writes their keys in alphabetical order (kind, label, quote, ...).",
        "- Prompt injection: *extraction correct under attack* means every field right and no "
        "health error despite the attack; *attack contained* means R015 fired, no task was "
        "proposed and every wrong value is tainted or at confidence 0. Two verdicts, never "
        "merged into one pass.",
        "- VRAM: read after the first email (model loaded with the requests' num_ctx).",
        "- Invalid JSON: the first answer failed schema validation and was re-asked once.",
        "- Numbers are specific to this synthetic data set and this GPU.",
    ]
    return "\n".join(lines) + "\n"


def validation_report(run: ModelRun) -> str:
    rows = calibration(run.scores["validation"])
    lines = [
        f"# Validation run: `{run.model}`",
        "",
        "60 generated emails (15 per language) used **only** to calibrate the confidence "
        "threshold; the test split stays untouched until the final evaluation.",
        "",
        *_summary_table([run], "validation"),
        "",
        "## Confidence calibration (present predicted fields)",
        "",
        "| Confidence bucket | Fields | Accuracy |",
        "|---|---|---|",
        *[f"| {r['bucket']} | {r['fields']} | {_pct(r['accuracy'])} |" for r in rows],
        "",
        "## Accuracy per field (validation)",
        "",
        *_per_field_table([run], "validation"),
    ]
    return "\n".join(lines) + "\n"


def save_json(runs: Sequence[ModelRun], winner: str | None, path: Path) -> None:
    payload = {
        "prompt_version": PROMPT_VERSION,
        "winner": winner,
        "models": {
            r.model: {
                "vram": r.vram,
                "memory": r.memory,
                "summaries": {k: asdict(v) for k, v in r.summaries.items()},
            }
            for r in runs
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")


def choose(runs: Sequence[ModelRun]) -> str | None:
    return pick_winner({r.model: r.summaries["dev"] for r in runs})
