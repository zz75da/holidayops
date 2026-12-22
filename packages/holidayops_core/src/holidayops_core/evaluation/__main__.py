"""CLI: ``python -m holidayops_core.evaluation {bench,validate}``.

``bench``    models on the dev split (+ the hand-written OOD set) -> evaluation/reports/bench-llm.*
``validate`` one model on the validation split -> calibration report + model review sheet
``external`` one model on the external negative sets (tasksource, local Enron) ->
             evaluation/reports/external-negatives.* (ids and counts only); cassettes in
             data/external/cassettes/ (gitignored: answers quote the emails)

Answers are recorded in evaluation/cassettes/<model>.jsonl and replayed on later runs, so a
report can be rebuilt without Ollama (``--offline``). One email at a time, one model in memory
at a time; the run stops if host memory crosses the safety limits (see ``memguard``).
"""

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path

from holidayops_core.evaluation import bench, negatives
from holidayops_core.evaluation.memguard import MemoryLimitError
from holidayops_core.extraction.llm import LLMError
from holidayops_core.extraction.schema import FIELD_NAMES
from holidayops_core.synthetic import emails as email_data
from holidayops_core.synthetic import ood, review_sheet
from holidayops_core.synthetic.emails import GoldEmail

DEFAULT_MODELS = ("qwen3:4b-instruct-2507-q4_K_M", "phi4-mini:3.8b-q4_K_M", "gemma4:e2b-it-q4_K_M")
REPORTS = Path("evaluation/reports")
CASSETTES = Path("evaluation/cassettes")
EXTERNAL_CASSETTES = Path("data/external/cassettes")
EXTERNAL_SETS = {
    # Local only (gitignored) until the owner has reviewed it; rebuilt by the fetch script.
    "tasksource": Path("evaluation/datasets/external/tasksource_negatives.json"),
    "enron": Path("data/external/enron/enron_sample.json"),  # local only
}
# Sets whose committed report holds aggregates only (no per-email rows or ids).
LOCAL_ONLY_SETS = frozenset({"enron"})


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m holidayops_core.evaluation")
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
    e = sub.add_parser("external", help="one model on the external negative sets")
    e.add_argument("--model", default=DEFAULT_MODELS[0])
    e.add_argument("--sets", default="tasksource,enron")
    e.add_argument("--limit", type=int, default=None)
    e.add_argument("--reload-every", type=int, default=20, help=reload_help)
    e.add_argument("--external-cassettes", type=Path, default=EXTERNAL_CASSETTES)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    base_url = None if args.offline else args.base_url
    progress = print
    try:
        if args.command == "external":
            return _external(args, base_url)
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


FETCH_HINT = "uv run --with pyarrow python evaluation/tools/external_data.py fetch"


def _external_sets(names: Sequence[str], limit: int | None) -> dict[str, list[GoldEmail]]:
    """Load the named sets. Both samples are local only: a missing one is skipped with a
    message; the run stops only if none is there."""
    out: dict[str, list[GoldEmail]] = {}
    for name in names:
        path = EXTERNAL_SETS.get(name)
        if path is None:
            raise SystemExit(f"unknown set {name!r}; use {sorted(EXTERNAL_SETS)}")
        if not path.exists():
            print(f"skipped {name}: {path} absent (local only; rebuild with {FETCH_HINT})")
            continue
        emails = json.loads(path.read_text(encoding="utf-8"))["emails"]
        golds = [negatives.as_gold(e, split=name) for e in emails]
        out[name] = golds[:limit] if limit else golds
    if not out:
        raise SystemExit(f"no external set on disk; rebuild with {FETCH_HINT}")
    return out


def _external(args: argparse.Namespace, base_url: str | None) -> int:
    sets = _external_sets([n.strip() for n in args.sets.split(",") if n.strip()], args.limit)
    run = bench.run_model(
        args.model,
        sets,
        cassettes=args.external_cassettes,
        base_url=base_url,
        progress=print,
        reload_every=args.reload_every,
    )
    results = {}
    for name, golds in sets.items():
        scores = [
            negatives.score_negative(g, o) for g, o in zip(golds, run.outcomes[name], strict=True)
        ]
        results[name] = (negatives.summarise_negatives(scores), scores)
    suffix = f"-smoke{args.limit}" if args.limit else ""
    report = args.reports / f"external-negatives{suffix}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        negatives.negatives_report(args.model, results, LOCAL_ONLY_SETS),
        encoding="utf-8",
        newline="\n",
    )
    data = {
        "model": args.model,
        "memory": run.memory,
        "vram": run.vram,
        "sets": {
            name: (
                {"summary": negatives.aggregate_only(summary)}
                if name in LOCAL_ONLY_SETS
                else {"summary": summary, "emails": negatives.scores_json(scores)}
            )
            for name, (summary, scores) in results.items()
        },
    }
    report.with_suffix(".json").write_text(
        json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"-> {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
