"""indexes for the request and dossier list orders

`GET /v1/requests` returns the newest 50 requests and `GET /v1/dossiers` the next 50 stays;
without an index on the sort key PostgreSQL reads and sorts the whole table (30.6 ms for
25,010 requests, growing with every email: docs/readiness/explain-top5.md). With the index it
reads 50 rows in key order.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        op.f("ix_ops_request_created_at"), "request", ["created_at"], unique=False, schema="ops"
    )
    op.create_index(
        op.f("ix_ops_dossier_travel_start"), "dossier", ["travel_start"], unique=False, schema="ops"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_ops_dossier_travel_start"), table_name="dossier", schema="ops")
    op.drop_index(op.f("ix_ops_request_created_at"), table_name="request", schema="ops")
