"""CLI: ``python -m holidayops_core.synthetic {emails,review-sheet}``."""

import argparse
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from holidayops_core.synthetic import emails as email_data
from holidayops_core.synthetic import ood, review_sheet


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m holidayops_core.synthetic")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("emails", help="generate the multilingual email dataset (JSONL)")
    gen.add_argument("--out", type=Path, default=Path("data/synthetic/emails/generated"))
    gen.add_argument("--seed", type=int, default=42)
    sheet = sub.add_parser("review-sheet", help="write the manual review sample (CSV)")
    sheet.add_argument("--out", type=Path, default=Path("evaluation/review_sheet.csv"))
    sheet.add_argument("--seed", type=int, default=42)
    sheet.add_argument("-n", type=int, default=40)
    sheet.add_argument("--ood", type=Path, default=ood.DEFAULT_PATH, help="hand-written OOD set")
    args = parser.parse_args(argv)

    emails = email_data.generate(args.seed)
    if args.command == "emails":
        paths = email_data.write_jsonl(emails, args.out)
        splits = Counter(e.split for e in emails)
        print(f"{len(emails)} emails ({dict(splits)}) -> {', '.join(map(str, paths.values()))}")
    else:
        picked = review_sheet.sample(emails, n=args.n)
        extra = ood.load(args.ood) if args.ood.exists() else []
        path = review_sheet.write([*picked, *extra], args.out)
        print(f"{len(picked)} generated + {len(extra)} OOD emails -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
