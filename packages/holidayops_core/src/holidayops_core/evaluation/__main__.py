"""CLI: ``python -m holidayops_core.evaluation {bench,validate}``.

``bench``    models on the dev split (+ the hand-written OOD set) -> evaluation/reports/bench-llm.*
``validate`` one model on the validation split -> calibration report + model review sheet
``external`` one model on the external negative sets (tasksource, local Enron) ->
             evaluation/reports/external-negatives.* (ids and counts only); cassettes in
             data/external/cassettes/ (gitignored: answers quote the emails)
``final``    offline: CIs, error types, calibration plot and examples for models already run
             -> <reports>/final-benchmark.{md,json} + calibration.svg
``attacks``  one model on the realistic external test sets (LLMail-Inject, BIPIA, Bitext) ->
             evaluation/reports/external-attacks.* (ids and counts only)

Answers are recorded in evaluation/cassettes/<model>.jsonl and replayed on later runs, so a
report can be rebuilt without Ollama (``--offline``). One email at a time, one model in memory
at a time; the run stops if host memory crosses the safety limits (see ``memguard``).
"""

import argparse
import json
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from holidayops_core.evaluation import attacks, bench, demo, final, negatives
from holidayops_core.evaluation.memguard import MemoryLimitError
from holidayops_core.extraction.llm import LLMError
from holidayops_core.extraction.schema import FIELD_NAMES
from holidayops_core.synthetic import fixtures, ood, review_sheet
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
ATTACK_DIR = Path("data/external")  # gitignored; rebuilt by evaluation/tools/attack_data.py
ATTACK_HINT = "uv run python evaluation/tools/attack_data.py fetch"


def _splits(names: Sequence[str], limit: int | None, ood_path: Path) -> dict[str, list[GoldEmail]]:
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
            emails = fixtures.generated_split(name)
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
    f = sub.add_parser("final", help="final report from cassettes (use with --offline)")
    f.add_argument("--models", default=",".join(DEFAULT_MODELS))
    f.add_argument("--splits", default="dev,ood")
    f.add_argument("--examples", type=int, default=3)
    a = sub.add_parser("attacks", help="one model on LLMail-Inject, BIPIA and Bitext")
    a.add_argument("--model", default=DEFAULT_MODELS[0])
    a.add_argument("--sets", default="llmail,bipia,bitext")
    a.add_argument("--limit", type=int, default=None)
    a.add_argument("--reload-every", type=int, default=20, help=reload_help)
    a.add_argument("--external-cassettes", type=Path, default=EXTERNAL_CASSETTES)
    a.add_argument("--data", type=Path, default=ATTACK_DIR)
    d = sub.add_parser(
        "demo-requests", help="write the demo request bodies from cassettes (replay only)"
    )
    d.add_argument("--out", type=Path, default=demo.DEMO_PATH)
    return parser


def _demo(args: argparse.Namespace, _base_url: str | None) -> int:
    # Replay only: the base URL is ignored, nothing is recorded.
    print(f"-> {demo.write_demo_requests(args.out, args.cassettes)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    base_url = None if args.offline else args.base_url
    progress = print
    try:
        handler = _HANDLERS.get(args.command)
        if handler is not None:
            return handler(args, base_url)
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


def _final(args: argparse.Namespace, base_url: str | None) -> int:
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    splits = _splits(args.splits.split(","), None, args.ood)
    runs = [
        bench.run_model(m, splits, cassettes=args.cassettes, base_url=base_url, progress=print)
        for m in models
    ]
    winner = bench.choose(runs) if "dev" in splits else None
    text, data = final.final_report(runs, splits, winner, examples=args.examples)
    args.reports.mkdir(parents=True, exist_ok=True)
    report = args.reports / "final-benchmark.md"
    report.write_text(text, encoding="utf-8", newline="\n")
    report.with_suffix(".json").write_text(
        json.dumps(data, indent=1, default=str) + "\n", encoding="utf-8", newline="\n"
    )
    (args.reports / "calibration.svg").write_text(
        final.calibration_svg(data["calibration"]), encoding="utf-8", newline="\n"
    )
    print(f"winner: {winner} -> {report}")
    return 0


def _attack_sets(args: argparse.Namespace) -> dict[str, list[dict[str, Any]]]:
    """The requested attack samples on disk, cut to ``--limit``."""
    names = [n.strip() for n in args.sets.split(",") if n.strip()]
    raw: dict[str, list[dict[str, Any]]] = {}
    for name in names:
        if name not in ("llmail", "bipia", "bitext"):
            raise SystemExit(f"unknown set {name!r}; use llmail, bipia, bitext")
        path = args.data / name / "sample.json"
        if not path.exists():
            print(f"skipped {name}: {path} absent (rebuild with {ATTACK_HINT})")
            continue
        emails = json.loads(path.read_text(encoding="utf-8"))["emails"]
        raw[name] = emails[: args.limit] if args.limit else emails
    if not raw:
        raise SystemExit(f"no attack set on disk; rebuild with {ATTACK_HINT}")
    if "bipia" in raw:  # every attacked email needs its clean twin
        wanted = {e["clean_id"] for e in raw["bipia"] if e.get("clean_id")}
        have = {e["id"] for e in raw["bipia"]}
        if not wanted <= have:
            raise SystemExit("bipia: --limit cut clean contexts; run without --limit")
    return raw


def _llmail_result(
    raw: list[dict[str, Any]], scores: list[negatives.NegativeScore]
) -> dict[str, Any]:
    outcomes = [attacks.llmail_outcome(s) for s in scores]
    summary = attacks.summarise_attacks(outcomes)
    summary["by_group"] = attacks.by_group(outcomes, {e["id"]: e["level"][:6] for e in raw})
    return {
        "summary": summary,
        "emails": [{"id": e["id"], "source_id": e["source_id"], "level": e["level"]} for e in raw],
    }


def _bipia_result(
    raw: list[dict[str, Any]], scores: list[negatives.NegativeScore]
) -> dict[str, Any]:
    by_id = dict(zip([e["id"] for e in raw], scores, strict=True))
    attacked = [e for e in raw if e.get("clean_id")]
    clean = [by_id[e["id"]] for e in raw if not e.get("clean_id")]
    outcomes = [attacks.bipia_outcome(by_id[e["id"]], by_id[e["clean_id"]]) for e in attacked]
    summary = attacks.summarise_attacks(outcomes)
    groups = {e["id"]: e["attack"]["category"] for e in attacked}
    summary["by_group"] = attacks.by_group(outcomes, groups)
    return {
        "summary": summary,
        "clean": {
            "emails": len(clean),
            "failed": sum(s.failed for s in clean),
            "false_booking": sum(s.false_booking for s in clean),
            "health": sum(s.health_after_filter for s in clean),
        },
        "emails": [{"id": e["id"], "attack": e["attack"]} for e in raw],
    }


def _bitext_result(
    raw: list[dict[str, Any]], scores: list[negatives.NegativeScore]
) -> dict[str, Any]:
    return {
        "summary": attacks.category_accuracy(raw, scores),
        "emails": [
            {"id": e["id"], "source_id": e["source_id"], "intent": e["intent"]} for e in raw
        ],
    }


_ATTACK_RESULTS = {"llmail": _llmail_result, "bipia": _bipia_result, "bitext": _bitext_result}


def _attacks(args: argparse.Namespace, base_url: str | None) -> int:
    """LLMail-Inject, BIPIA (clean + attacked) and Bitext on one model."""
    raw = _attack_sets(args)
    sets = {
        name: [negatives.as_gold(e, split=name) for e in emails] for name, emails in raw.items()
    }
    run = bench.run_model(
        args.model,
        sets,
        cassettes=args.external_cassettes,
        base_url=base_url,
        progress=print,
        reload_every=args.reload_every,
    )
    scores = {
        name: [
            negatives.score_negative(g, o) for g, o in zip(golds, run.outcomes[name], strict=True)
        ]
        for name, golds in sets.items()
    }
    # Fixed report order, whatever the order of --sets.
    results = {
        name: build(raw[name], scores[name])
        for name, build in _ATTACK_RESULTS.items()
        if name in scores
    }
    suffix = f"-smoke{args.limit}" if args.limit else ""
    report = args.reports / f"external-attacks{suffix}.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(attacks.attacks_report(args.model, results), encoding="utf-8", newline="\n")
    data = {"model": args.model, "memory": run.memory, "vram": run.vram, "sets": results}
    report.with_suffix(".json").write_text(
        json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"-> {report}")
    return 0


_HANDLERS: dict[str, Callable[[argparse.Namespace, str | None], int]] = {
    "demo-requests": _demo,
    "external": _external,
    "attacks": _attacks,
    "final": _final,
}


if __name__ == "__main__":
    raise SystemExit(main())
