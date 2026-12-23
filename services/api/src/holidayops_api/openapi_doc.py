"""The committed OpenAPI document (``docs/api/openapi.json``) and its breaking-change check.

CI regenerates the document from the code and fails when it differs from the committed one, so
every API change is reviewed as a diff of the contract. When the change breaks clients
(an operation, parameter, property or documented response removed, or a parameter or
property newly required), ``docs/api/CHANGELOG.md`` must carry a section for the new
``info.version`` that says ``Breaking`` (ADR 024: the URL version changes only for a major
break).

    holidayops-api openapi            # check: committed == generated
    holidayops-api openapi --write    # regenerate the committed document
    holidayops-api openapi --base B   # also: breaking changes since document B (CI: the PR base)
"""

import json
import tempfile
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from holidayops_api.config import Settings
from holidayops_api.main import create_app

DOC_PATH = Path("docs/api/openapi.json")
CHANGELOG_PATH = Path("docs/api/CHANGELOG.md")
METHODS = ("get", "put", "post", "delete", "patch")


def generate() -> dict[str, Any]:
    """The document the code produces. No database and no real key are needed: the engine is
    lazy and the public key is a throwaway one (it does not appear in the document)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key()
    pem = key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "public.pem"
        path.write_bytes(pem)
        settings = Settings.model_validate(
            {
                "DATABASE_URL": "postgresql+psycopg://openapi@localhost/none",
                "JWT_PUBLIC_KEY_PATH": str(path),
            }
        )
        app = create_app(settings)
        document: dict[str, Any] = app.openapi()
        app.state.engine.dispose()
    return document


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _operations(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for path, item in (doc.get("paths") or {}).items():
        for method in METHODS:
            if method in item:
                out[f"{method.upper()} {path}"] = item[method]
    return out


def _params(op: dict[str, Any]) -> dict[str, bool]:
    return {f"{p['in']}:{p['name']}": bool(p.get("required")) for p in op.get("parameters") or []}


def _operation_breaks(name: str, op: dict[str, Any], new_op: dict[str, Any]) -> list[str]:
    old_p, new_p = _params(op), _params(new_op)
    problems = [f"{name}: parameter removed: {p}" for p in old_p if p not in new_p]
    problems += [
        f"{name}: parameter now required: {p}"
        for p, req in new_p.items()
        if req and not old_p.get(p, False)
    ]
    removed = set(op.get("responses") or {}) - set(new_op.get("responses") or {})
    problems += [f"{name}: success response removed: {c}" for c in sorted(removed) if c[0] == "2"]
    return problems


def _schema_breaks(name: str, schema: dict[str, Any], new_schema: dict[str, Any]) -> list[str]:
    old_props = set(schema.get("properties") or {})
    new_props = set(new_schema.get("properties") or {})
    problems = [f"{name}: property removed: {p}" for p in sorted(old_props - new_props)]
    newly_required = set(new_schema.get("required") or []) - set(schema.get("required") or [])
    return problems + [f"{name}: property now required: {p}" for p in sorted(newly_required)]


def breaking_changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """What a client written against ``old`` could see fail against ``new``."""
    problems = []
    new_ops = _operations(new)
    for name, op in _operations(old).items():
        if name in new_ops:
            problems += _operation_breaks(name, op, new_ops[name])
        else:
            problems.append(f"operation removed: {name}")
    new_schemas = (new.get("components") or {}).get("schemas") or {}
    for name, schema in ((old.get("components") or {}).get("schemas") or {}).items():
        if name in new_schemas:
            problems += _schema_breaks(name, schema, new_schemas[name])
        else:
            problems.append(f"schema removed: {name}")
    return problems


def changelog_allows(version: str, changelog: str) -> bool:
    """A ``## <version>`` section that says ``Breaking``."""
    sections = changelog.split("\n## ")
    return any(
        s.split("\n", 1)[0].strip().startswith(version) and "Breaking" in s for s in sections
    )


def check(committed: Path = DOC_PATH) -> list[str]:
    """The committed document is missing or differs from the code."""
    new = generate()
    if not committed.exists():
        return [f"{committed} is missing: run `holidayops-api openapi --write`"]
    old_text = committed.read_text(encoding="utf-8")
    if old_text != render(new):
        return [
            f"{committed} differs from the code: run `holidayops-api openapi --write` "
            "and review the diff"
        ]
    return []


def check_against_base(base: dict[str, Any], current: dict[str, Any], changelog: str) -> list[str]:
    """Breaking changes since the base document that the changelog does not announce."""
    found = breaking_changes(base, current)
    version = str((current.get("info") or {}).get("version", ""))
    if found and (
        version == str((base.get("info") or {}).get("version"))
        or not changelog_allows(version, changelog)
    ):
        return [
            *found,
            f"breaking changes need a new info.version and a '## {version} … Breaking' section "
            f"in {CHANGELOG_PATH}",
        ]
    return []
