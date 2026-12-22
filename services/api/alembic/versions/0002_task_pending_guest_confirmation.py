"""task status pending_guest_confirmation (ADR 020)

A severe allergy's F&B task is created but held until the guest confirms it (rule R017).
The status column is VARCHAR + CHECK (no native enum), so only the CHECK changes.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_service_task_task_status"
_OLD = ("todo", "in_progress", "done")
_NEW = ("pending_guest_confirmation", *_OLD)


def _check(values: tuple[str, ...]) -> str:
    return "status IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    op.drop_constraint(op.f(_NAME), "service_task", schema="ops", type_="check")
    op.create_check_constraint(op.f(_NAME), "service_task", _check(_NEW), schema="ops")


def downgrade() -> None:
    # Held tasks would violate the old CHECK: release them to the normal queue first.
    op.execute(
        "UPDATE ops.service_task SET status = 'todo' WHERE status = 'pending_guest_confirmation'"
    )
    op.drop_constraint(op.f(_NAME), "service_task", schema="ops", type_="check")
    op.create_check_constraint(op.f(_NAME), "service_task", _check(_OLD), schema="ops")
