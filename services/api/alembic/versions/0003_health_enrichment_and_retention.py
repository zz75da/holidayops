"""health enrichment fields, task health notes, diet lead times, retention (ADR 021, 022)

- traveller_health: derived allergen / diet fields (health data, same table, no new grant);
- service_task_health: health notes of tasks, split from service_task (readable by the
  back-office role) and, like request_health, granted to nobody;
- diet_lead_time: reference data edited by Purchasing, seeded with assumptions;
- dietary_aggregate: anonymous counts kept after the retention purge;
- inbound_email.purged_at, request.health_purged_at: retention markers (idempotent job).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIETS = (
    "vegetarian", "vegan", "pescatarian", "halal", "kosher", "no_pork", "no_beef",
    "no_alcohol", "other",
)  # fmt: skip
_CLASSES = (
    "food_allergy", "food_intolerance", "medical_condition", "dietary_preference",
    "other_health",
)  # fmt: skip
_STRICTNESS = ("strict", "flexible", "unknown")


def _enum(values: tuple[str, ...], name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    th = "traveller_health"
    op.add_column(th, sa.Column("normalized_class", _enum(_CLASSES, "health_class")), schema="ops")
    op.add_column(
        th,
        sa.Column(
            "allergen_codes",
            postgresql.ARRAY(sa.String(length=32)),
            server_default="{}",
            nullable=False,
        ),
        schema="ops",
    )
    for flag in ("cross_contamination", "anaphylaxis_risk"):
        op.add_column(
            th,
            sa.Column(flag, sa.Boolean(), server_default=sa.false(), nullable=False),
            schema="ops",
        )
    op.add_column(th, sa.Column("diet_code", _enum(_DIETS, "diet_code")), schema="ops")
    op.add_column(
        th, sa.Column("diet_strictness", _enum(_STRICTNESS, "diet_strictness")), schema="ops"
    )
    op.add_column(th, sa.Column("taxonomy_version", sa.String(length=20)), schema="ops")

    op.add_column(
        "inbound_email", sa.Column("purged_at", sa.DateTime(timezone=True)), schema="ops"
    )
    op.add_column(
        "request", sa.Column("health_purged_at", sa.DateTime(timezone=True)), schema="ops"
    )

    op.create_table(
        "service_task_health",
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("notes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["ops.service_task.id"],
            name=op.f("fk_service_task_health_task_id_service_task"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("task_id", name=op.f("pk_service_task_health")),
        schema="ops",
    )
    op.create_table(
        "diet_lead_time",
        sa.Column("camp_id", sa.UUID(), nullable=True),
        sa.Column("diet_code", _enum(_DIETS, "diet_code"), nullable=False),
        sa.Column("lead_days", sa.SmallInteger(), nullable=False),
        sa.Column("is_assumption", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.String(length=150), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "lead_days BETWEEN 1 AND 365", name=op.f("ck_diet_lead_time_lead_days_range")
        ),
        sa.ForeignKeyConstraint(
            ["camp_id"], ["ops.camp.id"], name=op.f("fk_diet_lead_time_camp_id_camp")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_diet_lead_time")),
        sa.UniqueConstraint(
            "camp_id",
            "diet_code",
            name=op.f("uq_diet_lead_time_camp_id"),
            postgresql_nulls_not_distinct=True,
        ),
        schema="ops",
    )
    op.create_table(
        "dietary_aggregate",
        sa.Column("camp_id", sa.UUID(), nullable=False),
        sa.Column("night", sa.Date(), nullable=False),
        sa.Column("code_kind", sa.String(length=16), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("guests", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["camp_id"], ["ops.camp.id"], name=op.f("fk_dietary_aggregate_camp_id_camp")
        ),
        sa.PrimaryKeyConstraint(
            "camp_id", "night", "code_kind", "code", name=op.f("pk_dietary_aggregate")
        ),
        schema="ops",
    )
    # Seeded defaults (every camp): placeholders for the synthetic agency, to be confirmed by
    # Purchasing, who can edit them through the API (ADR 021).
    op.execute(
        "INSERT INTO ops.diet_lead_time (camp_id, diet_code, lead_days, is_assumption, note, "
        "updated_by) VALUES "
        "(NULL, 'kosher', 21, true, 'assumption: certified kosher products to a remote camp', "
        "'migration 0003'), "
        "(NULL, 'halal', 14, true, 'assumption: certified halal products to a remote camp', "
        "'migration 0003')"
    )
    # Deliberately no GRANT: service_task_health is health data (API + audit only);
    # diet_lead_time and dietary_aggregate are served by the API only for now.


def downgrade() -> None:
    op.drop_table("dietary_aggregate", schema="ops")
    op.drop_table("diet_lead_time", schema="ops")
    op.drop_table("service_task_health", schema="ops")
    op.drop_column("request", "health_purged_at", schema="ops")
    op.drop_column("inbound_email", "purged_at", schema="ops")
    for column in (
        "taxonomy_version",
        "diet_strictness",
        "diet_code",
        "anaphylaxis_risk",
        "cross_contamination",
        "allergen_codes",
        "normalized_class",
    ):
        op.drop_column("traveller_health", column, schema="ops")
