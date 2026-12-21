"""Operator commands: seed data, service accounts.

safariops-api seed
safariops-api create-service-account --name worker --scopes request.create
"""

import argparse
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from safariops_api.config import get_settings
from safariops_api.db import make_engine, make_session_factory
from safariops_api.models import ServiceAccount
from safariops_api.security.api_keys import generate_api_key
from safariops_api.seed import seed_demo, seed_reference
from safariops_core.permissions.actions import Action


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="safariops-api")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="insert reference and demo data").set_defaults(func=cmd_seed)
    sa = sub.add_parser("create-service-account", help="create a scoped API key")
    sa.add_argument("--name", required=True)
    sa.add_argument("--scopes", nargs="+", required=True, choices=[a.value for a in Action])
    sa.set_defaults(func=cmd_create_service_account)
    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
