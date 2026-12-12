"""Persist global queue admission and job mutation identities."""

import sqlalchemy as sa
from alembic import op

revision = "0018_queue_controls"
down_revision = "0017_analysis_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analysis_job", sa.Column("mutation_id", sa.Uuid))
    controls = op.create_table(
        "analysis_queue_control",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("paused", sa.Boolean(create_constraint=True), nullable=False),
        sa.CheckConstraint("id = 1"),
    )
    op.bulk_insert(controls, [{"id": 1, "paused": False}])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT paused FROM analysis_queue_control")):
        raise RuntimeError("Resume the analysis queue before downgrading.")
    op.drop_table("analysis_queue_control")
    op.drop_column("analysis_job", "mutation_id")
