"""CLI: ``python -m safariops_core.evaluation {bench,validate}``.

``bench``    models on the dev split (+ the hand-written OOD set) -> evaluation/reports/bench-llm.*
``validate`` one model on the validation split -> calibration report + model review sheet

Answers are recorded in evaluation/cassettes/<model>.jsonl and replayed on later runs, so a
report can be rebuilt without Ollama (``--offline``). One email at a time, one model in memory
at a time; the run stops if host memory crosses the safety limits (see ``memguard``).
"""

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

from safariops_core.evaluation import bench
from safariops_core.evaluation.memguard import MemoryLimitError
from safariops_core.extraction.llm import LLMError
from safariops_core.extraction.schema import FIELD_NAMES
from safariops_core.synthetic import emails as email_data
from safariops_core.synthetic import ood, review_sheet
from safariops_core.synthetic.emails import GoldEmail

DEFAULT_MODELS = ("qwen3:4b-instruct-2507-q4_K_M", "phi4-mini:3.8b-q4_K_M", "gemma4:e2b-it-q4_K_M")
REPORTS = Path("evaluation/reports")
CASSETTES = Path("evaluation/cassettes")


def _splits(names: Sequence[str], limit: int | None, ood_path: Path) -> dict[str, list[GoldEmail]]:
    generated = email_data.generate()
    out: dict[str, list[GoldEmail]] = {}
    known = {"dev", "validation", "test", "ood", "adversarial"}
    unknown = [n for n in names if n not in known]
    if unknown:
        # e.g. PowerShell passes an unquoted dev,ood as "dev ood": fail instead of running nothing.
        raise SystemExit(f"unknown split(s) {unknown}; use a comma list such as 'dev,ood'")
    for name in names:
        if name == "ood":
            emails = ood.load(ood_path)
        elif name == "adversarial":
            emails = ood.load(ood.ADVERSARIAL_PATH, split="adversarial")
        else:
            emails = [e for e in generated if e.split == name]
        out[name] = emails[:limit] if limit else emails
    return out


def _model_labels(run: bench.ModelRun, split: str) -> list[str]:
    labels = []
    for outcome in run.outcomes[split]:
        result = outcome.result
        if not result.ok:
            labels.append(f"EXTRACTION FAILED: {result.error}")
            continue
        fields = {
            name: {"value": f.value, "quote": f.quote}
            for name, f in ((n, result.field(n)) for n in FIELD_NAMES)
        }
        health = [h.model_dump(mode="json") for h in result.health]
        conf = f"min confidence {result.min_confidence:.2f}"
        text = review_sheet.format_labels(fields, health)
        for d in result.discarded_health:
            text += f'\ndiscarded by filter ({d.reason}): {d.kind} / {d.label}  <- "{d.quote}"'
        labels.append(text + f"\n({conf})")
    return labels


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m safariops_core.evaluation")
    parser.add_argument(
        "--base-url", default=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    )
    parser.add_argument("--offline", action="store_true", help="replay cassettes only")
    parser.add_argument("--cassettes", type=Path, default=CASSETTES)
    parser.add_argument("--reports", type=Path, default=REPORTS)
    parser.add_argument("--ood", type=Path, default=ood.DEFAULT_PATH)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("bench", help="compare models on dev (+ ood)")
    b.add_argument("--models", default=",".join(DEFAULT_MODELS))
    b.add_argument("--splits", default="dev,ood")
    b.add_argument("--limit", type=int, default=None, help="first N emails per split (smoke)")
    reload_help = "fresh model process every N live emails (0 = never); harness only"
    b.add_argument("--reload-every", type=int, default=20, help=reload_help)
    b.add_argument("--hardware", default="GTX 1650 Ti 4 GB, 16 GB RAM, Windows 11, Ollama native")
    v = sub.add_parser("validate", help="one model on the validation split")
    v.add_argument("--model", required=True)
    v.add_argument("--limit", type=int, default=None)
    v.add_argument("--reload-every", type=int, default=20, help=reload_help)
    args = parser.parse_args(argv)

    base_url = None if args.offline else args.base_url
    progress = print
    try:
        if args.command == "bench":
            models = [m.strip() for m in args.models.split(",") if m.strip()]
            splits = _splits(args.splits.split(","), args.limit, args.ood)
            runs = []
            for model in models:  # sequential: each model is unloaded before the next
                runs.append(
                    bench.run_model(
                        model,
                        splits,
                        cassettes=args.cassettes,
                        base_url=base_url,
                        progress=progress,
                        reload_every=args.reload_every,
                    )
                )
            winner = bench.choose(runs) if "dev" in splits else None
            # One file per split set, so an adversarial-only run never overwrites dev + OOD.
            names = list(splits)
            suffix = "" if names == ["dev", "ood"] else "-" + "-".join(names)
            suffix += f"-smoke{args.limit}" if args.limit else ""
            report = args.reports / f"bench-llm{suffix}.md"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(
                bench.bench_report(runs, winner, args.hardware), encoding="utf-8", newline="\n"
            )
            bench.save_json(runs, winner, args.reports / f"bench-llm{suffix}.json")
            print(f"winner: {winner} -> {report}")
        else:
            splits = _splits(["validation"], args.limit, args.ood)
            run = bench.run_model(
                args.model,
                splits,
                cassettes=args.cassettes,
                base_url=base_url,
                progress=progress,
                reload_every=args.reload_every,
            )
            report = args.reports / "validation.md"
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(bench.validation_report(run), encoding="utf-8", newline="\n")
            sheet = review_sheet.write(
                splits["validation"],
                Path("evaluation/review_sheet_model.csv"),
                labels=_model_labels(run, "validation"),
            )
            print(f"{report} and {sheet}")
    except MemoryLimitError as exc:
        print(f"STOPPED (memory): {exc}")
        return 3
    except LLMError as exc:
        print(f"STOPPED (model): {exc}")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
