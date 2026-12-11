"""Persist analysis jobs and their committed checkpoints."""

import sqlalchemy as sa
from alembic import op

revision = "0017_analysis_queue"
down_revision = "0016_analysis_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analysis_job",
        sa.Column("sequence", sa.Integer, primary_key=True),
        sa.Column("run_id", sa.Uuid, nullable=False, unique=True),
        sa.Column("game_id", sa.Uuid, nullable=False),
        sa.Column("equivalence", sa.String(64), nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("priority", sa.Integer, nullable=False),
        sa.Column("committed_steps", sa.Integer, nullable=False),
        sa.Column("checkpoint", sa.JSON(none_as_null=True)),
        sa.Column("reason", sa.String),
        sa.Column("lease", sa.Uuid),
        sa.Column("updated_at_ms", sa.BigInteger, nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id", "game_id"],
            ["analysis_run.id", "analysis_run.game_id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','paused','completed','failed','cancelled')"
        ),
        sa.CheckConstraint("(status = 'running') = (lease IS NOT NULL)"),
        sa.CheckConstraint("status NOT IN ('paused','failed','cancelled') OR reason IS NOT NULL"),
        sa.CheckConstraint("committed_steps > 0 OR checkpoint IS NULL"),
        sa.CheckConstraint("committed_steps >= 0 AND priority BETWEEN -100 AND 100"),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "uq_analysis_job_active",
        "analysis_job",
        ["game_id", "equivalence"],
        unique=True,
        sqlite_where=sa.text("status IN ('queued','running','paused')"),
    )
    op.create_index("ix_analysis_job_schedule", "analysis_job", ["status", "priority", "sequence"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM analysis_job)")):
        raise RuntimeError("Cannot downgrade a populated analysis queue.")
    op.drop_table("analysis_job")
