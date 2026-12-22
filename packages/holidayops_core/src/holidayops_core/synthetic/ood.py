"""Hand-written out-of-distribution (OOD) emails, scored separately from the generated set.

They are not produced by the template generator: freer style, forwarded chains, long threads,
mixed languages, vague requests, agent shorthand, an allergy described without the word
"allergy" and a prompt-injection attempt. Drafted by the AI assistant, to be reviewed by a
human (see ``review_sheet.csv``). Every gold quote is verified on load.
"""

import json
from pathlib import Path

from holidayops_core.synthetic.emails import GoldEmail, verify

DEFAULT_PATH = Path("evaluation/datasets/ood_emails.json")
# Prompt-injection variants and benign look-alikes, to measure rule R015 (ADR 019).
ADVERSARIAL_PATH = Path("evaluation/datasets/adversarial_emails.json")


def load(path: Path = DEFAULT_PATH, split: str = "ood") -> list[GoldEmail]:
    emails = [GoldEmail(**raw) for raw in json.loads(path.read_text(encoding="utf-8"))]
    for email in emails:
        if email.split != split:
            raise ValueError(f"{email.id}: emails of {path.name} must have split {split!r}")
        verify(email)
    return emails
