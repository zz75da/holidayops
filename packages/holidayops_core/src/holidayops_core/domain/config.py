"""Domain configuration: the operator, its resorts and the booking-reference format.

Everything brand-specific (operator name, country, resort names and aliases, the reference
prefix) lives in one versioned file, ``domain.json`` next to this module. The extraction
prompt, the resort catalogue, the email generator, the API seed and description, and the
back-office header read it from here; no module hard-codes the operator.

The published project uses a fictional operator (see the README, "Why the domain is
fictional"). Another hospitality operator, a safari-lodge company for example, is a new
``domain.json``. Changing it changes the extraction prompt, so ``PROMPT_VERSION`` and
``PROMPT_FINGERPRINT`` must be bumped and the benchmark re-run: the fingerprint guard
refuses to record answers until then.
"""

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

DOMAIN_PATH = Path(__file__).with_name("domain.json")

Closure = tuple[tuple[int, int], tuple[int, int]]


@dataclass(frozen=True)
class Operator:
    name: str  # e.g. "Southern Cross Collection"
    short_name: str  # how guests address the team, e.g. "Southern Cross"
    business: str  # e.g. "holiday resort operator"
    country: str
    product: str  # name of this software, shown in the UI
    email_domain: str  # synthetic mail domain (reserved .test TLD)


@dataclass(frozen=True)
class Resort:
    code: str
    name: str
    region: str
    closure: Closure | None  # yearly, inclusive; None when open all year
    aliases: tuple[str, ...]
    lodge: bool  # rooms are lodge rooms rather than cabins (seed data)


@dataclass(frozen=True)
class DomainConfig:
    version: str
    operator: Operator
    reference_prefix: str
    reference_example: str
    resorts: tuple[Resort, ...]

    @property
    def reference_pattern(self) -> re.Pattern[str]:
        """A booking reference: ``<prefix>-YYYY-NNNNN``."""
        return re.compile(rf"^{re.escape(self.reference_prefix)}-\d{{4}}-\d{{5}}$")

    @property
    def reference_format(self) -> str:
        return f"{self.reference_prefix}-YYYY-NNNNN"


def _closure(raw: Any) -> Closure | None:
    if raw is None:
        return None
    (m1, d1), (m2, d2) = raw
    return ((int(m1), int(d1)), (int(m2), int(d2)))


def parse(data: dict[str, Any]) -> DomainConfig:
    op = data["operator"]
    ref = data["dossier_reference"]
    resorts = tuple(
        Resort(
            code=r["code"],
            name=r["name"],
            region=r["region"],
            closure=_closure(r.get("closure")),
            aliases=tuple(r.get("aliases", ())),
            lodge=bool(r.get("lodge", False)),
        )
        for r in data["resorts"]
    )
    codes = [r.code for r in resorts]
    if len(set(codes)) != len(codes) or not resorts:
        raise ValueError(f"resort codes must be unique and non-empty: {codes}")
    config = DomainConfig(
        version=data["version"],
        operator=Operator(
            name=op["name"],
            short_name=op["short_name"],
            business=op["business"],
            country=op["country"],
            product=op["product"],
            email_domain=op["email_domain"],
        ),
        reference_prefix=ref["prefix"],
        reference_example=ref["example"],
        resorts=resorts,
    )
    if not config.reference_pattern.match(config.reference_example):
        raise ValueError(f"reference example {config.reference_example!r} not in its own format")
    return config


def load(path: Path = DOMAIN_PATH) -> DomainConfig:
    return parse(json.loads(path.read_text(encoding="utf-8")))


@cache
def current() -> DomainConfig:
    """The configuration every module uses (``domain.json`` next to this module)."""
    return load()
