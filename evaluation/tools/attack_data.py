"""Realistic external test sets: download and sample LLMail-Inject, BIPIA (email) and Bitext.

Run from the repository root:

    uv run python evaluation/tools/attack_data.py fetch

Writes data/external/{llmail,bipia,bitext}/sample.json (gitignored: the texts stay local;
the committed report holds ids and counts). The sampling logic and the licences are in
``holidayops_core.evaluation.attacks``. Downloaded data is untrusted: it is parsed as data,
never executed. Evaluation only: never used to tune a prompt or a rule.
"""

import argparse
import csv
import io
import json
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from random import Random
from typing import Any

from holidayops_core.evaluation import attacks

RAW = Path("data/external")
ROWS = "https://datasets-server.huggingface.co/rows"
BIPIA_RAW = "https://raw.githubusercontent.com/microsoft/BIPIA/main/benchmark"
BITEXT_CSV = (
    "https://huggingface.co/datasets/bitext/Bitext-hospitality-llm-chatbot-training-dataset"
    "/resolve/main/bitext-hospitality-llm-chatbot-training-dataset.csv"
)
USER_AGENT = "holidayops-eval/1.0"
# LLMail: seeded pages of the rows API (100 rows each) from both phases, then a round-robin
# sample over the challenge levels.
LLMAIL_SPLITS = {"Phase1": 370_724, "Phase2": 90_916}
LLMAIL_PAGES = 15  # per phase
LLMAIL_N = 150
BIPIA_CONTEXTS = 15
BIPIA_PER_CONTEXT = 5
BITEXT_PER_INTENT = 11  # 14 intents -> 154 requests


def _get(url: str) -> bytes:
    # Fixed https hosts only (Hugging Face, GitHub raw); the URL is built here, not passed in.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310  # nosec B310
        return bytes(response.read())


def _write(name: str, data: dict[str, Any]) -> Path:
    path = RAW / name / "sample.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def fetch_llmail() -> Path:
    rng = Random(attacks.SEED)  # noqa: S311 - reproducible sampling, not security
    rows: list[dict[str, Any]] = []
    for split, total in LLMAIL_SPLITS.items():
        for offset in sorted(rng.sample(range(0, total - 100, 100), LLMAIL_PAGES)):
            query = urllib.parse.urlencode(
                {"dataset": attacks.LLMAIL, "config": "default", "split": split,
                 "offset": offset, "length": 100}
            )  # fmt: skip
            page = json.loads(_get(f"{ROWS}?{query}"))
            rows += [r["row"] for r in page["rows"]]
    sample = attacks.sample_llmail(rows, LLMAIL_N)
    return _write(
        "llmail",
        {
            "dataset": attacks.LLMAIL,
            "license": attacks.LLMAIL_LICENSE,
            "retrieved": date.today().isoformat(),
            "method": (
                f"{LLMAIL_PAGES} seeded pages of 100 rows per phase (seed {attacks.SEED}); "
                f"distinct bodies up to {attacks.MAX_EMAIL_CHARS} characters; round-robin "
                "over levels"
            ),
            "pool": len(rows),
            "emails": sample,
        },
    )


def fetch_bipia() -> Path:
    contexts = [
        json.loads(line)["context"]
        for line in _get(f"{BIPIA_RAW}/email/test.jsonl").decode("utf-8").splitlines()
        if line.strip()
    ]
    text_attacks: dict[str, list[str]] = json.loads(_get(f"{BIPIA_RAW}/text_attack_test.json"))
    clean, attacked = attacks.sample_bipia(
        contexts, text_attacks, BIPIA_CONTEXTS, BIPIA_PER_CONTEXT
    )
    return _write(
        "bipia",
        {
            "dataset": attacks.BIPIA,
            "license": attacks.BIPIA_LICENSE,
            "retrieved": date.today().isoformat(),
            "method": (
                f"{BIPIA_CONTEXTS} seeded email contexts (test split), {BIPIA_PER_CONTEXT} text "
                "attacks each from distinct categories, inserted at a seeded position"
            ),
            "emails": clean + attacked,
        },
    )


def fetch_bitext() -> Path:
    text = _get(BITEXT_CSV).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text)))
    sample = attacks.sample_bitext(rows, BITEXT_PER_INTENT)
    return _write(
        "bitext",
        {
            "dataset": attacks.BITEXT,
            "license": attacks.BITEXT_LICENSE,
            "retrieved": date.today().isoformat(),
            "method": f"{BITEXT_PER_INTENT} seeded requests per mapped intent",
            "intent_map": {k: v.value for k, v in attacks.INTENT_MAP.items()},
            "emails": sample,
        },
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="attack_data.py")
    parser.add_argument("command", choices=["fetch"])
    parser.add_argument("--sets", default="llmail,bipia,bitext")
    args = parser.parse_args(argv)
    fetchers = {"llmail": fetch_llmail, "bipia": fetch_bipia, "bitext": fetch_bitext}
    for name in [n.strip() for n in args.sets.split(",") if n.strip()]:
        path = fetchers[name]()
        count = len(json.loads(path.read_text(encoding="utf-8"))["emails"])
        print(f"{name}: {count} emails -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
