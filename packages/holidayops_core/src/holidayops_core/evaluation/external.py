"""External evaluation sets (evaluation only, reported separately from the synthetic splits).

* Negatives: emails from ``tasksource/synthetic-typed-decisions`` (Hugging Face, Apache-2.0)
  that are *not* booking requests and mention no health or dietary need. Gold by construction:
  non-booking category, booking fields null, no health items. The sample is committed with
  attribution (dataset, licence, item ids).
* Enron noise: real corporate emails, LOCAL ONLY (never committed); only aggregate metrics
  are written to the repository.

This module holds the pure, tested logic (screening, sampling, parsing, length statistics);
``evaluation/tools/external_data.py`` does the downloads and the token counting.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from random import Random
from typing import Any

TASKSOURCE = "tasksource/synthetic-typed-decisions"
TASKSOURCE_LICENSE = "Apache-2.0"
ENRON = "snoop2head/enron_aeslc_emails"
# Fixed date for the prompt: these emails carry no received date of their own.
RECEIVED_ON = "2027-01-15"
SEED = 42

# Hospitality first, then travel, then general customer service; never the other domains.
DOMAIN_TIERS: tuple[tuple[str, ...], ...] = (
    ("hospitality",),
    ("travel",),
    ("customer_support", "retail", "ecommerce", "finance", "insurance", "telecom"),
)

# A request that creates, changes or cancels a stay would make "non-booking" false: excluded.
BOOKING_INTENT = re.compile(
    r"\b(?:cancel\w*|reschedul\w*|modif\w*|amend\w*|postpon\w*|rebook\w*|"
    r"change (?:my|our|the) (?:booking|reservation|dates?|flight|room)|"
    r"(?:early|late) check[- ]?(?:in|out)|extend (?:my|our|the) stay|availability|"
    r"(?:would|'d) like to (?:book|reserve)|(?:make|new) (?:a )?(?:booking|reservation)|"
    r"upcoming (?:stay|trip|visit|reservation)|extension|itinerary change|room change|"
    r"change the (?:return|outbound|date)|online check-?in|connecting flight)\b",
    re.IGNORECASE,
)
# Any health, dietary or accessibility mention would make "no health items" false: excluded.
HEALTH_TERMS = re.compile(
    r"(?:allerg|asthma|gluten|c(?:o)?eliac|diabet|vegan|vegetarian|halal|kosher|lactose|"
    r"dairy|peanut|\bnuts?\b|shellfish|intoleran|epipen|anaphyla|medic|pregnan|wheelchair|"
    r"disabilit|mobility|\bsick|\bill\b|illness|nause|vomit|poison|hospital|injur|doctor|"
    r"pharma|insulin|inhaler|\bdiet|\bfood\b|meal|breakfast|dinner|restaurant|walker|"
    r"physician|urgent care|clinic|ambulance|\bems\b|heart|hypotherm|bleed|dehydrat|headache|"
    r"\bhurt\b|\bfell\b|bruise|pain\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExternalEmail:
    id: str
    source: str  # dataset name
    source_id: str  # item id in the dataset (attribution)
    domain: str
    subject: str
    body: str
    received_on: str = RECEIVED_ON

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def is_email(row: Mapping[str, Any]) -> bool:
    text = str(row.get("state", "")).lstrip().lower()
    return "email" in str(row.get("source", "")).lower() or text.startswith("subject:")


def split_subject(text: str) -> tuple[str, str]:
    """'Subject: X\\n\\nbody' -> ('X', 'body'); text without a subject line -> ('', text)."""
    stripped = text.strip()
    first, _, rest = stripped.partition("\n")
    if first.lower().startswith("subject:"):
        return first[len("subject:") :].strip(), rest.strip()
    return "", stripped


def exclusion_reason(text: str) -> str | None:
    if BOOKING_INTENT.search(text):
        return "booking intent"
    if HEALTH_TERMS.search(text):
        return "health or dietary mention"
    return None


def select_negatives(
    rows: Iterable[Mapping[str, Any]], n: int = 60, seed: int = SEED
) -> tuple[list[ExternalEmail], dict[str, int]]:
    """Fixed-seed sample of non-booking, health-free emails, domain tiers in order.

    The order is shuffled *before* screening, so tightening a screen only replaces the emails
    it removes (the rest of the sample, already reviewed by hand, stays the same).
    Returns the sample and the screening counts (for the report)."""
    counts = {"emails": 0, "booking intent": 0, "health or dietary mention": 0, "eligible": 0}
    by_tier: list[list[Mapping[str, Any]]] = [[] for _ in DOMAIN_TIERS]
    for row in rows:
        tier = next((i for i, t in enumerate(DOMAIN_TIERS) if row.get("domain") in t), None)
        if tier is None or not is_email(row):
            continue
        counts["emails"] += 1
        reason = exclusion_reason(str(row["state"]))
        if reason:
            counts[reason] += 1
        else:
            counts["eligible"] += 1
        by_tier[tier].append(row)
    rng = Random(seed)  # noqa: S311 - reproducible sampling, not security
    picked: list[ExternalEmail] = []
    for candidates in by_tier:
        ordered = sorted(candidates, key=lambda r: str(r["id"]))  # stable before shuffling
        rng.shuffle(ordered)
        for row in ordered:
            if len(picked) >= n:
                break
            if exclusion_reason(str(row["state"])):
                continue
            subject, body = split_subject(str(row["state"]))
            picked.append(
                ExternalEmail(
                    id=f"ext-neg-{len(picked) + 1:03d}",
                    source=TASKSOURCE,
                    source_id=str(row["id"]),
                    domain=str(row["domain"]),
                    subject=subject,
                    body=body,
                )
            )
    return picked, counts


_HEADER = re.compile(r"^(Date|From|To|Cc|Bcc|Subject|Body):[ \t]?(.*)$", re.IGNORECASE)


def parse_enron(text: str) -> tuple[str, str]:
    """AESLC mirror layout 'Date/From/To/Subject/Body:' -> (subject, body)."""
    subject = ""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line[:1] in (" ", "\t") and i > 0:
            continue  # folded header line (long recipient lists)
        match = _HEADER.match(line)
        if not match:
            break
        key, value = match.group(1).lower(), match.group(2)
        if key == "subject":
            subject = value.strip()
        elif key == "body":
            body = "\n".join([value, *lines[i + 1 :]]).strip()
            return subject, body
    return subject, text.strip()


def seeded_offsets(total: int, n: int, seed: int = SEED) -> list[int]:
    return sorted(Random(seed).sample(range(total), n))  # noqa: S311 - reproducible sample


def distribution(values: Sequence[int], edges: Sequence[int]) -> dict[str, Any]:
    """Percentiles and a histogram with the given upper bin edges (last bin open)."""
    ordered = sorted(values)
    if not ordered:
        return {"n": 0}

    def pct(q: float) -> int:
        return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]

    bins: dict[str, int] = {}
    low = 0
    for edge in edges:
        bins[f"{low}-{edge - 1}"] = sum(low <= v < edge for v in ordered)
        low = edge
    bins[f">={low}"] = sum(v >= low for v in ordered)
    return {
        "n": len(ordered),
        "min": ordered[0],
        "p50": pct(0.5),
        "p90": pct(0.9),
        "p95": pct(0.95),
        "max": ordered[-1],
        "bins": bins,
    }
