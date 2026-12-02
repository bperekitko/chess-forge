"""Add local training resources and their access preferences."""

import sqlalchemy as sa
from alembic import op

revision = "0003_library"
down_revision = "0002_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "resource",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(2000)),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("category", sa.String(80)),
        sa.Column("competency_labels", sa.JSON(), nullable=False),
        sa.Column("recommended_level", sa.String(80)),
        sa.Column("difficulty", sa.String(80)),
        sa.Column("url", sa.String(2048)),
        sa.Column("reference", sa.String(500)),
        sa.Column("access_model", sa.String(16)),
        sa.Column("origin", sa.String(16), nullable=False),
        sa.Column("archived", sa.Boolean(create_constraint=True), nullable=False),
        sa.CheckConstraint("length(trim(name)) BETWEEN 1 AND 120", name="resource_name_length"),
        sa.CheckConstraint(
            "resource_type IN ('platform','book','course','material','position','tool','video')",
            name="resource_type_values",
        ),
        sa.CheckConstraint(
            "access_model IN ('free','partial','paid')", name="resource_access_model"
        ),
        sa.CheckConstraint("origin IN ('built_in','user_defined')", name="resource_origin"),
    )
    op.create_table(
        "resource_access",
        sa.Column("resource_id", sa.Uuid(), sa.ForeignKey("resource.id"), primary_key=True),
        sa.Column("availability", sa.String(16), nullable=False),
        sa.Column("access_status", sa.String(16), nullable=False),
        sa.CheckConstraint(
            "availability IN ('unknown','available','unavailable')", name="resource_availability"
        ),
        sa.CheckConstraint(
            "access_status IN ('unknown','has_access','owned','no_access')",
            name="resource_access_status",
        ),
    )


def downgrade() -> None:
    op.drop_table("resource_access")
    op.drop_table("resource")
