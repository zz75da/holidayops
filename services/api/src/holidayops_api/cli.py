"""Operator commands: seed data, service accounts, retention.

holidayops-api seed
holidayops-api demo-requests
holidayops-api create-service-account --name worker --scopes request.create
holidayops-api purge-health [--days N] [--today YYYY-MM-DD] [--dry-run]
holidayops-api openapi [--write] [--base PATH]
"""

import argparse
import json
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from holidayops_api import openapi_doc
from holidayops_api.config import get_settings
from holidayops_api.db import make_engine, make_session_factory
from holidayops_api.demo import load_demo_requests
from holidayops_api.models import ServiceAccount
from holidayops_api.retention import purge_health
from holidayops_api.security.api_keys import generate_api_key
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_core.permissions.actions import Action


def _session() -> Session:
    return make_session_factory(make_engine(get_settings().database_url))()


def cmd_seed(_: argparse.Namespace) -> int:
    with _session() as session:
        ref = seed_reference(session)
        demo = seed_demo(session, date.today())
        session.commit()
    print(f"reference data: {'inserted' if ref else 'already present'}")
    print(f"demo data: {'inserted' if demo else 'already present'}")
    return 0


def cmd_demo_requests(_: argparse.Namespace) -> int:
    with _session() as session:
        result = load_demo_requests(session)
        session.commit()
    print(f"demo requests: {result.created} inserted, {result.skipped} already present")
    return 0


def cmd_create_service_account(args: argparse.Namespace) -> int:
    scopes = [Action(s).value for s in args.scopes]  # rejects unknown actions
    with _session() as session:
        if session.scalar(select(ServiceAccount).where(ServiceAccount.name == args.name)):
            print(f"service account {args.name!r} already exists")
            return 1
        key = generate_api_key()
        session.add(
            ServiceAccount(
                name=args.name, key_prefix=key.prefix, key_hash=key.key_hash, scopes=scopes
            )
        )
        session.commit()
    # Shown once, to the operator's terminal only.
    print(key.plaintext)
    return 0


def cmd_purge_health(args: argparse.Namespace) -> int:
    days = args.days if args.days is not None else get_settings().health_retention_days
    today = date.fromisoformat(args.today) if args.today else date.today()
    with _session() as session:
        report = purge_health(session, today=today, retention_days=days, dry_run=args.dry_run)
        if args.dry_run:
            session.rollback()
        else:
            session.commit()
    print(report.summary())  # counts only, never health details
    return 0


def cmd_openapi(args: argparse.Namespace) -> int:
    if args.write:
        openapi_doc.DOC_PATH.parent.mkdir(parents=True, exist_ok=True)
        openapi_doc.DOC_PATH.write_text(
            openapi_doc.render(openapi_doc.generate()), encoding="utf-8", newline="\n"
        )
        print(f"-> {openapi_doc.DOC_PATH}")
        return 0
    problems = openapi_doc.check()
    if args.base:
        base = json.loads(Path(args.base).read_text(encoding="utf-8"))
        changelog = openapi_doc.CHANGELOG_PATH
        problems += openapi_doc.check_against_base(
            base,
            openapi_doc.generate(),
            changelog.read_text(encoding="utf-8") if changelog.exists() else "",
        )
    for p in problems:
        print(f"FAIL {p}")
    if not problems:
        print("OK: the committed OpenAPI document matches the code")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="holidayops-api")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="insert reference and demo data").set_defaults(func=cmd_seed)
    sub.add_parser(
        "demo-requests", help="insert the demo requests (recorded answers, idempotent)"
    ).set_defaults(func=cmd_demo_requests)
    sa = sub.add_parser("create-service-account", help="create a scoped API key")
    sa.add_argument("--name", required=True)
    sa.add_argument("--scopes", nargs="+", required=True, choices=[a.value for a in Action])
    sa.set_defaults(func=cmd_create_service_account)
    purge = sub.add_parser(
        "purge-health", help="purge health and diet data N days after departure (ADR 022)"
    )
    purge.add_argument("--days", type=int, help="retention days (default HEALTH_RETENTION_DAYS)")
    purge.add_argument("--today", help="reference date, YYYY-MM-DD (default: today)")
    purge.add_argument("--dry-run", action="store_true", help="count, change nothing")
    purge.set_defaults(func=cmd_purge_health)
    api_doc = sub.add_parser("openapi", help="check (or --write) docs/api/openapi.json")
    api_doc.add_argument("--write", action="store_true", help="regenerate the document")
    api_doc.add_argument("--base", help="base document: fail on unannounced breaking changes")
    api_doc.set_defaults(func=cmd_openapi)
    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
