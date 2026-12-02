"""Add plan rationale and committed import receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0005_plan_import"
down_revision = "0004_planner"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "training_plan_version",
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
    )
    op.create_table(
        "plan_import_receipt",
        sa.Column("token", sa.Uuid(), primary_key=True),
        sa.Column("plan_id", sa.Uuid(), nullable=False, unique=True),
        sa.Column("approval_digest", sa.LargeBinary(32), nullable=False),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["training_plan.id"], deferrable=True, initially="DEFERRED"
        ),
    )


def downgrade() -> None:
    op.drop_table("plan_import_receipt")
    op.drop_column("training_plan_version", "rationale")
