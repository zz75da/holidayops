"""Alembic environment: migrations of the `ops` and `audit` schemas only."""

from alembic import context
from sqlalchemy import create_engine, pool

from holidayops_api.config import get_settings
from holidayops_api.models import Base

MANAGED_SCHEMAS = {"ops", "audit"}
target_metadata = Base.metadata


def _url() -> str:
    # Tests and tools may pass an explicit URL through the Alembic config.
    configured = context.config.get_main_option("sqlalchemy.url")
    return configured or get_settings().database_url


def include_name(name: str | None, type_: str, parent_names: object) -> bool:
    if type_ == "schema":
        return name in MANAGED_SCHEMAS
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        include_schemas=True,
        include_name=include_name,
        version_table_schema="ops",
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            version_table_schema="ops",
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
