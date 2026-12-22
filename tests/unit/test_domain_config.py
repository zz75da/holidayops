"""Domain configuration (domain.json): the only source of operator, resort and brand text."""

import dataclasses
import json
from pathlib import Path

import pytest

from holidayops_api.seed import CAMPS as SEED_CAMPS
from holidayops_core.domain import config
from holidayops_core.domain.catalog import CAMPS
from holidayops_core.extraction.extractor import (
    DOSSIER_REFERENCE,
    PROMPT_FINGERPRINT_DATE,
    CampRef,
    build_system_prompt,
)

DEFAULT = config.current()
RAW = json.loads(config.DOMAIN_PATH.read_text(encoding="utf-8"))

# A completely different operator: every brand-specific value differs from the default.
OTHER = config.parse(
    {
        "version": "test.1",
        "operator": {
            "name": "Zebra Ridge Lodges",
            "short_name": "Zebra Ridge",
            "business": "safari lodge company",
            "country": "Kenya",
            "product": "LodgeOps",
            "email_domain": "zebra-ridge.test",
        },
        "dossier_reference": {"prefix": "ZR", "example": "ZR-2027-00042"},
        "resorts": [
            {"code": r["code"], "name": f"Zebra Ridge Lodge {i}", "region": f"Region {i}"}
            for i, r in enumerate(RAW["resorts"])
        ],
    }
)


def _refs(cfg: config.DomainConfig) -> list[CampRef]:
    return [CampRef(r.code, r.name) for r in cfg.resorts]


def _prompt_values(cfg: config.DomainConfig) -> list[str]:
    """The configured values the prompt uses."""
    op = cfg.operator
    return [op.business, op.country, cfg.reference_example] + [r.name for r in cfg.resorts]


def _brand_values(cfg: config.DomainConfig) -> list[str]:
    return [cfg.operator.name, cfg.operator.short_name, *_prompt_values(cfg)]


def test_default_configuration_is_the_catalogue_and_the_seed() -> None:
    assert [(c.code, c.name, c.region, c.closure, c.aliases) for c in CAMPS] == [
        (r.code, r.name, r.region, r.closure, r.aliases) for r in DEFAULT.resorts
    ]
    assert [(s.code, s.name, s.lodge) for s in SEED_CAMPS] == [
        (r.code, r.name, r.lodge) for r in DEFAULT.resorts
    ]
    assert DOSSIER_REFERENCE.match(DEFAULT.reference_example)
    assert DEFAULT.reference_format == "SO-YYYY-NNNNN"


def test_prompt_is_built_only_from_the_configuration() -> None:
    """Swap every configured value for another operator's: no default brand text survives,
    and swapping back reproduces the frozen prompt exactly, so nothing else is brand text."""
    day = PROMPT_FINGERPRINT_DATE
    default_prompt = build_system_prompt(_refs(DEFAULT), day, DEFAULT)
    other_prompt = build_system_prompt(_refs(OTHER), day, OTHER)
    for value in _brand_values(DEFAULT):
        assert value not in other_prompt, value
    for value in _prompt_values(OTHER):
        assert value in other_prompt, value
    swapped_back = other_prompt
    pairs = sorted(
        zip(_prompt_values(OTHER), _prompt_values(DEFAULT), strict=True),
        key=lambda p: -len(p[0]),  # longest first: a resort name contains the short name
    )
    for other_value, default_value in pairs:
        swapped_back = swapped_back.replace(other_value, default_value)
    assert swapped_back == default_prompt
    assert build_system_prompt(_refs(DEFAULT), day) == default_prompt  # default = domain.json


def test_invalid_configurations_are_refused(tmp_path: Path) -> None:
    dup = json.loads(json.dumps(RAW))
    dup["resorts"][1]["code"] = dup["resorts"][0]["code"]
    with pytest.raises(ValueError, match="unique"):
        config.parse(dup)
    bad = json.loads(json.dumps(RAW))
    bad["dossier_reference"]["example"] = "XX-1"
    with pytest.raises(ValueError, match="not in its own format"):
        config.parse(bad)
    path = tmp_path / "domain.json"
    path.write_text(json.dumps(RAW), encoding="utf-8")
    assert config.load(path) == DEFAULT


def test_reference_pattern_follows_the_prefix() -> None:
    assert OTHER.reference_pattern.match("ZR-2027-00001")
    assert not OTHER.reference_pattern.match("SO-2027-00001")
    assert OTHER.reference_format == "ZR-YYYY-NNNNN"


def test_generated_emails_take_operator_names_from_the_configuration() -> None:
    from holidayops_core.synthetic import emails

    assert DEFAULT.operator == emails._OP
    text = " ".join(e.body for e in emails.generate())
    assert f"{DEFAULT.operator.name} wrote" in text
    assert dataclasses.replace(DEFAULT.operator, name="X").name == "X"


def test_backoffice_brand_context() -> None:
    from django.http import HttpRequest

    from holidayops_bo.context_processors import brand

    assert brand(HttpRequest()) == {
        "brand_product": DEFAULT.operator.product,
        "brand_operator": DEFAULT.operator.name,
    }
