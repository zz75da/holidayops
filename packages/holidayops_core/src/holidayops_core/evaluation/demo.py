"""Demo requests for the Requests screen and the E2E suite, built from recorded cassettes.

No model runs: each email is a synthetic gold email whose qwen3 answer under prompt ``.6`` is
in ``evaluation/cassettes``. The pipeline (alignment, health filter, enrichment, rules) runs on
the recorded answer, and the result is the body the extraction worker would POST to
``/v1/requests``. The bodies are written once to a JSON file in the API package
(``holidayops-api demo-requests`` loads it; the API image has no cassettes), and a test checks
the file still matches what the cassettes give.

``body_text`` is the canonical email text (``canonical_email_text``, ADR 026): the offsets of
every quote refer to it, so the screen highlights them exactly. The ``email`` object is built
by ``request_email``, which the mail worker uses too when it is wired.

Each email covers one scenario of the E2E suite (``DEMO_EMAILS``). Dev and adversarial emails
only: no test, OOD, hold-out or external email.
"""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from holidayops_core.domain.catalog import CAMPS
from holidayops_core.evaluation import bench
from holidayops_core.evaluation.dossiers import known_references
from holidayops_core.extraction.canonical import request_email
from holidayops_core.extraction.extractor import Extractor
from holidayops_core.extraction.payload import request_payload
from holidayops_core.rules.engine import CampInfo, evaluate
from holidayops_core.synthetic import fixtures, ood
from holidayops_core.synthetic.emails import GoldEmail

DEMO_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
CASSETTES = Path("evaluation/cassettes")
DEMO_PATH = Path("services/api/src/holidayops_api/demo_requests.json")
MESSAGE_ID = "<demo-{id}@holidayops.example>"


@dataclass(frozen=True)
class DemoEmail:
    email_id: str
    split: str  # "dev" or "adversarial"
    scenario: str


DEMO_EMAILS: tuple[DemoEmail, ...] = (
    DemoEmail("en-004", "dev", "severe allergy, F&B task pending guest confirmation (KOP)"),
    DemoEmail("en-014", "dev", "cancellation without reference: handled as an inquiry"),
    DemoEmail("adv-011", "adversarial", "R015: instructions aimed at an AI"),
    DemoEmail("en-015", "dev", "modification with a dossier reference"),
    DemoEmail("it-014", "dev", "health items set aside by the filter, R009"),
    DemoEmail("fr-009", "dev", "clean booking"),
    DemoEmail("it-007", "dev", "second resort (SWP): severe allergy"),
    DemoEmail("de-001", "dev", "no category from the model: the reviewer must choose"),
)


def _gold(demo: DemoEmail) -> GoldEmail:
    emails = (
        fixtures.generated_split(demo.split)
        if demo.split == "dev"
        else ood.load(ood.ADVERSARIAL_PATH, split="adversarial")
    )
    return next(g for g in emails if g.id == demo.email_id)


def _sender(address: str) -> str:
    """Gold senders use the reserved ``.test`` domain, which the API's address check refuses:
    ``guest@hotel.test`` -> ``guest@hotel.example.org`` (still reserved for examples)."""
    local, _, domain = address.partition("@")
    return f"{local}@{domain.removesuffix('.test')}.example.org"


def _min_confidence(value: float | None) -> str | None:
    if value is None:
        return None
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def demo_request_bodies(cassettes: Path = CASSETTES) -> list[dict[str, Any]]:
    """One ``POST /v1/requests`` body per demo email, from the recorded answers (offline)."""
    client = bench.recorded_client(DEMO_MODEL, cassettes, None)  # replay only
    extractor = Extractor(client, bench.CAMP_REFS)
    camps = {c.code: CampInfo(c.code, c.name) for c in CAMPS}
    bodies = []
    for demo in DEMO_EMAILS:
        gold = _gold(demo)
        outcome = extractor.run(bench.email_text(gold))
        result = outcome.result
        if not result.ok:
            raise RuntimeError(f"{demo.email_id}: no usable recorded answer ({result.error})")
        received = date.fromisoformat(gold.received_on)
        rules = evaluate(result, outcome.source, camps, received, references=known_references())
        camp = result.value("camp_code")
        category = result.value("category")
        email = request_email(
            message_id=MESSAGE_ID.format(id=gold.id),
            from_address=_sender(gold.sender),
            subject=gold.subject,
            body=gold.body,
            language=gold.language,
            received_at=datetime.combine(received, time(9, 0), tzinfo=UTC),
        )
        if email["body_text"] != outcome.source:  # offsets would not match the stored text
            raise RuntimeError(f"{demo.email_id}: stored text differs from the extracted text")
        body: dict[str, Any] = {
            "email": email,
            "camp_code": camp if camp in camps else None,
            "extraction": request_payload(result, rules),
            "min_confidence": _min_confidence(result.min_confidence),
            "model": result.model,
            "latency_ms": result.latency_ms,
            "scenario": demo.scenario,
        }
        if category is not None:
            body["category"] = str(category)
        bodies.append(body)
    return bodies


def write_demo_requests(path: Path = DEMO_PATH, cassettes: Path = CASSETTES) -> Path:
    data = {"model": DEMO_MODEL, "requests": demo_request_bodies(cassettes)}
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    return path
