"""Hand-written out-of-distribution (OOD) emails, scored separately from the generated set.

They are not produced by the template generator: freer style, forwarded chains, long threads,
mixed languages, vague requests, agent shorthand, an allergy described without the word
"allergy" and a prompt-injection attempt. Drafted by the AI assistant, to be reviewed by a
human (see ``review_sheet.csv``). Every gold quote is verified on load.
"""

import json
from pathlib import Path

from holidayops_core.synthetic import fixtures
from holidayops_core.synthetic.emails import GoldEmail, verify

DEFAULT_PATH = fixtures.OOD_PATH
# Prompt-injection variants and benign look-alikes, to measure rule R015 (ADR 019).
ADVERSARIAL_PATH = fixtures.ADVERSARIAL_PATH
_MANIFEST_NAMES = {DEFAULT_PATH: "ood", ADVERSARIAL_PATH: "adversarial"}


def load(path: Path = DEFAULT_PATH, split: str = "ood") -> list[GoldEmail]:
    """Load a hand-written set; the committed fixtures are checked against the manifest."""
    name = _MANIFEST_NAMES.get(path)
    if name is not None:
        fixtures.check(name, path)
    emails = [GoldEmail(**raw) for raw in json.loads(path.read_text(encoding="utf-8"))]
    for email in emails:
        if email.split != split:
            raise ValueError(f"{email.id}: emails of {path.name} must have split {split!r}")
        verify(email)
    return emails
