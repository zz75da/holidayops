"""External evaluation data: download the samples and measure them against the token budget.

Run from the repository root (the extra packages are a temporary overlay, not project deps):

    uv run --with pyarrow python evaluation/tools/external_data.py fetch
    uv run --with "tokenizers<1" python evaluation/tools/external_data.py measure

``fetch``   tasksource parquet -> data/external/tasksource/ (local), the 60-email negative
            sample -> evaluation/datasets/external/tasksource_negatives.json (with attribution;
            gitignored while the repository is public and the owner has not reviewed it);
            50 Enron emails at seeded offsets through the Hugging Face rows API
            -> data/external/enron/enron_sample.json (LOCAL ONLY, gitignored).
``measure`` exact prompt token counts with the Qwen3 tokenizer, calibrated on the token counts
            Ollama recorded in the cassettes; writes aggregates only to
            evaluation/reports/external-token-budget.{md,json} and a runtime estimate.

Downloaded data is untrusted: it is parsed as data, never executed.
"""

import argparse
import json
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

from holidayops_core.evaluation import external
from holidayops_core.evaluation.__main__ import CASSETTES, _splits
from holidayops_core.evaluation.bench import CAMP_REFS, email_text
from holidayops_core.extraction.extractor import EmailText, Extractor
from holidayops_core.extraction.llm import FakeLLMClient, LLMRequest, OllamaOptions, request_key
from holidayops_core.synthetic import ood

RAW = Path("data/external")
TASKSOURCE_RAW = RAW / "tasksource"
ENRON_SAMPLE = RAW / "enron" / "enron_sample.json"
NEGATIVES = Path("evaluation/datasets/external/tasksource_negatives.json")
TOKENIZER = RAW / "tokenizers" / "qwen3-4b-instruct-2507.json"
TOKENIZER_URL = "https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/resolve/main/tokenizer.json"
REPORT = Path("evaluation/reports/external-token-budget")
MODEL = "qwen3:4b-instruct-2507-q4_K_M"
HF = "https://huggingface.co/api/datasets"
ROWS = "https://datasets-server.huggingface.co/rows"
ENRON_ROWS = 535_703
ENRON_N = 50
USER_AGENT = "holidayops-eval/1.0"


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
        return bytes(response.read())


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


# ----------------------------------------------------------------------------- fetch
def fetch() -> None:
    import pyarrow.parquet as pq  # noqa: PLC0415 - optional overlay package, fetch only

    rows: list[dict[str, Any]] = []
    for split in ("train", "validation", "test"):
        path = TASKSOURCE_RAW / f"{split}.parquet"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            urls = json.loads(_get(f"{HF}/{external.TASKSOURCE}/parquet/default/{split}"))
            path.write_bytes(_get(urls[0]))
        rows += pq.read_table(path).to_pylist()
    sample, counts = external.select_negatives(rows)
    _write_json(
        NEGATIVES,
        {
            "dataset": external.TASKSOURCE,
            "license": external.TASKSOURCE_LICENSE,
            "url": f"https://huggingface.co/datasets/{external.TASKSOURCE}",
            "selection": (
                "emails (source mentions email or text starts with 'Subject:') in the domain "
                f"tiers {[list(t) for t in external.DOMAIN_TIERS]}, minus booking intents and "
                f"health or dietary mentions (regexes in holidayops_core.evaluation.external), "
                f"shuffled with seed {external.SEED}, tiers in order"
            ),
            "gold": "category not in {new_booking, modification, cancellation}; booking fields "
            "null; no health items",
            "review": (
                "all 60 emails read by hand: the first draw let 10 through (health: walker, "
                "fall, heart condition, hypothermia, accident, dehydration, headache; booking: "
                "stay extension, itinerary change, room change); the regexes were tightened, "
                "not the sample edited (docs/ai-validation-log.md)"
            ),
            "screening": counts,
            "emails": [e.to_dict() for e in sample],
        },
    )
    print(f"tasksource: {len(sample)} negatives -> {NEGATIVES} (screening {counts})")

    enron: list[dict[str, Any]] = []
    if ENRON_SAMPLE.exists():
        print(f"enron: {ENRON_SAMPLE} already there (delete it to re-fetch)")
        return
    for offset in external.seeded_offsets(ENRON_ROWS, ENRON_N):
        query = urllib.parse.urlencode(
            {"dataset": external.ENRON, "config": "default", "split": "train"}
            | {"offset": offset, "length": 1}
        )
        text = json.loads(_get(f"{ROWS}?{query}"))["rows"][0]["row"]["text"]
        subject, body = external.parse_enron(text)
        enron.append(
            external.ExternalEmail(
                f"enron-{len(enron) + 1:03d}", external.ENRON, str(offset), "enron", subject, body
            ).to_dict()
        )
    _write_json(ENRON_SAMPLE, {"dataset": external.ENRON, "local_only": True, "emails": enron})
    print(f"enron: {len(enron)} emails -> {ENRON_SAMPLE} (local only)")


# ----------------------------------------------------------------------------- measure
class _Counter:
    def __init__(self) -> None:
        from tokenizers import Tokenizer  # noqa: PLC0415 - optional overlay package

        if not TOKENIZER.exists():
            TOKENIZER.parent.mkdir(parents=True, exist_ok=True)
            TOKENIZER.write_bytes(_get(TOKENIZER_URL))
        self._tok = Tokenizer.from_file(str(TOKENIZER))

    def text(self, text: str) -> int:
        return len(self._tok.encode(text, add_special_tokens=False).ids)

    def request(self, req: LLMRequest) -> int:
        # Qwen chat template as rendered by Ollama for a system + user turn.
        chat = (
            f"<|im_start|>system\n{req.system}<|im_end|>\n"
            f"<|im_start|>user\n{req.prompt}<|im_end|>\n<|im_start|>assistant\n"
        )
        return self.text(chat)


def _cassette() -> tuple[str, dict[str, dict[str, Any]]]:
    digest = json.loads((CASSETTES / "models.json").read_text(encoding="utf-8"))[MODEL]
    entries = {}
    for line in (CASSETTES / "qwen3-4b-instruct-2507-q4-k-m.jsonl").read_text("utf-8").splitlines():
        entry = json.loads(line)
        entries[entry["key"]] = entry
    return digest, entries


def _fit(xs: list[tuple[float, float]], ys: list[float]) -> tuple[float, float, float]:
    """Least squares y = a + b*x1 + c*x2 (normal equations, 3x3, Cramer's rule)."""
    n = len(ys)
    s1 = sum(x[0] for x in xs)
    s2 = sum(x[1] for x in xs)
    s11 = sum(x[0] * x[0] for x in xs)
    s22 = sum(x[1] * x[1] for x in xs)
    s12 = sum(x[0] * x[1] for x in xs)
    sy = sum(ys)
    s1y = sum(x[0] * y for x, y in zip(xs, ys, strict=True))
    s2y = sum(x[1] * y for x, y in zip(xs, ys, strict=True))
    m = [[n, s1, s2], [s1, s11, s12], [s2, s12, s22]]
    v = [sy, s1y, s2y]

    def det(a: list[list[float]]) -> float:
        return (
            a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
            - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
            + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0])
        )

    d = det(m)
    out = []
    for col in range(3):
        mc = [row[:] for row in m]
        for r in range(3):
            mc[r][col] = v[r]
        out.append(det(mc) / d)
    return out[0], out[1], out[2]


def measure() -> None:
    counter = _Counter()
    extractor = Extractor(FakeLLMClient([]), CAMP_REFS)
    digest, entries = _cassette()
    window = OllamaOptions().num_ctx

    # 1. Calibration: tokenizer count vs the prompt_eval_count Ollama recorded (prompt v5).
    golds = [
        e
        for split in _splits(["dev", "ood", "adversarial"], None, ood.DEFAULT_PATH).values()
        for e in split
    ]
    diffs, recorded = [], []
    for gold in golds:
        req = extractor.request_for(email_text(gold))
        entry = entries.get(request_key(MODEL, req, digest))
        if entry and entry.get("prompt_tokens"):
            diffs.append(entry["prompt_tokens"] - counter.request(req))
            recorded.append(entry)
    offset = round(statistics.median(diffs))
    reserve = max(e["completion_tokens"] for e in recorded)
    xs = [(float(e["prompt_tokens"]), float(e["completion_tokens"])) for e in recorded]
    a, b, c = _fit(xs, [float(e["latency_ms"]) for e in recorded])
    median_completion = statistics.median(e["completion_tokens"] for e in recorded)
    mean_ms = statistics.mean(e["latency_ms"] for e in recorded)

    # 2. External sets.
    # Both samples are local only: a missing one is skipped (run fetch to rebuild it).
    sources = {"tasksource negatives": NEGATIVES, "enron (local only)": ENRON_SAMPLE}
    sets = {
        name: json.loads(path.read_text("utf-8"))["emails"]
        for name, path in sources.items()
        if path.exists()
    }
    for name in sources.keys() - sets.keys():
        print(f"skipped {name}: {sources[name]} absent (run fetch)")
    result: dict[str, Any] = {
        "window": window,
        "calibration": {
            "emails": len(diffs),
            "offset_median": offset,
            "offset_min": min(diffs),
            "offset_max": max(diffs),
            "answer_reserve_max_recorded": reserve,
            "answer_median": median_completion,
            "latency_mean_ms": round(mean_ms),
            "recorded_prompt_range": [min(int(x[0]) for x in xs), max(int(x[0]) for x in xs)],
            "latency_fit_ms": {
                "a": round(a),
                "per_prompt_token": round(b, 2),
                "per_answer_token": round(c, 2),
            },
        },
        "sets": {},
    }
    edges = [512, 768, 1024, 1280, 1536, 1792, 2048, 3072, 4096]
    for name, emails in sets.items():
        prompts, bodies, over_window, over_budget, ms = [], [], [], [], 0.0
        for email in emails:
            text = EmailText(
                email["subject"], email["body"], date.fromisoformat(email["received_on"])
            )
            prompt = counter.request(extractor.request_for(text)) + offset
            prompts.append(prompt)
            bodies.append(counter.text(email["body"]))
            if prompt >= window:
                over_window.append(email["id"])
            if prompt + reserve >= window:
                over_budget.append(email["id"])
            # Ollama still answers an over-window prompt (truncated); the check refuses it after.
            ms += a + b * min(prompt, window) + c * median_completion
        result["sets"][name] = {
            "emails": len(emails),
            "prompt_tokens": external.distribution(prompts, edges),
            "body_tokens": external.distribution(bodies, edges),
            "over_window_ids": over_window,
            "over_budget_ids": over_budget,
            # Lower bound: the measured mean rate (prompts of 587-790 tokens). Upper bound: the
            # fit, which charges every extra prompt token (extrapolated past the recorded range).
            "runtime_min_low": round(len(emails) * mean_ms / 60000, 1),
            "runtime_min_high": round(ms / 60000, 1),
        }
    _write_json(REPORT.with_suffix(".json"), result)
    REPORT.with_suffix(".md").write_text(_report(result), encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))


def _report(result: dict[str, Any]) -> str:
    cal = result["calibration"]
    window = result["window"]
    lines = [
        "# External sets: token budget (measured before the run)",
        "",
        "Generated by `evaluation/tools/external_data.py measure`. Aggregates and local ids only:",
        "no Enron text is committed.",
        "",
        f"- Window: `num_ctx` {window} (prompt + answer). Over-window prompts are truncated by",
        "  Ollama and refused by the context check: each one is a visible extraction error.",
        f"- Token counts: Qwen3 tokenizer, calibrated on the {cal['emails']} prompts Ollama "
        f"recorded (difference {cal['offset_min']} to {cal['offset_max']} tokens: exact).",
        "- 'Over budget' = prompt + the longest recorded answer "
        f"({cal['answer_reserve_max_recorded']} tokens) reaches {window}: at risk of an answer "
        "cut short.",
        "- Email preprocessing unchanged (decision of 2026-12-22): long emails are not truncated.",
        "",
        "| Set | Emails | Prompt p50 | p90 | p95 | max | Over window | Over budget | Runtime |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, s in result["sets"].items():
        d = s["prompt_tokens"]
        lines.append(
            f"| {name} | {s['emails']} | {d['p50']} | {d['p90']} | {d['p95']} | {d['max']} | "
            f"{len(s['over_window_ids'])} | {len(s['over_budget_ids'])} | "
            f"{s['runtime_min_low']}-{s['runtime_min_high']} min |"
        )
    lines += ["", "## Length distribution (prompt tokens, including the system prompt)", ""]
    names = list(result["sets"])
    lines += ["| Bin | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    bins = result["sets"][names[0]]["prompt_tokens"]["bins"]
    for b in bins:
        row = " | ".join(str(result["sets"][n]["prompt_tokens"]["bins"][b]) for n in names)
        lines.append(f"| {b} | {row} |")
    lines += ["", "## Email body only (tokens)", ""]
    lines += ["| Set | p50 | p90 | p95 | max |", "|---|---|---|---|---|"]
    for name, s in result["sets"].items():
        d = s["body_tokens"]
        lines.append(f"| {name} | {d['p50']} | {d['p90']} | {d['p95']} | {d['max']} |")
    lines += ["", "## Emails over the window or the budget", ""]
    for name, s in result["sets"].items():
        ids = ", ".join(s["over_budget_ids"]) or "none"
        win = ", ".join(s["over_window_ids"]) or "none"
        lines.append(f"- {name}: over window {win}; over budget {ids}")
    lines += [
        "",
        "## Runtime",
        "",
        f"Low: measured mean {cal['latency_mean_ms'] / 1000:.1f} s per email (recorded prompts "
        f"{cal['recorded_prompt_range'][0]}-{cal['recorded_prompt_range'][1]} tokens). High: "
        "least-squares fit on prompt and answer tokens, extrapolated to the longer prompts.",
        "Model time only; add about 2 minutes for loads and the periodic reloads.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="external_data")
    parser.add_argument("command", choices=["fetch", "measure"])
    args = parser.parse_args(argv)
    fetch() if args.command == "fetch" else measure()
    return 0


if __name__ == "__main__":
    sys.exit(main())
