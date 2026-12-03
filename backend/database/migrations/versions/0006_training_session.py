"""Persist immutable mission references and training execution."""

import sqlalchemy as sa
from alembic import op

revision = "0006_training_session"
down_revision = "0005_plan_import"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "training_session",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("mission_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("budget_minutes", sa.Integer(), nullable=False),
        sa.Column("planned_minutes", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.Text(), nullable=False),
        sa.Column("finished_at", sa.Text()),
        sa.Column("anchor_ms", sa.BigInteger()),
        sa.ForeignKeyConstraint(
            ["version_id", "mission_id"], ["daily_mission.version_id", "daily_mission.id"]
        ),
        sa.UniqueConstraint("day", "mission_id"),
        sa.CheckConstraint("status IN ('in_progress', 'completed', 'partial')"),
        sa.CheckConstraint("budget_minutes > 0 AND planned_minutes > 0 AND revision >= 1"),
        sa.CheckConstraint("(status = 'in_progress') = (finished_at IS NULL)"),
        sa.CheckConstraint("status = 'in_progress' OR anchor_ms IS NULL"),
    )
    op.create_index(
        "training_session_one_unfinished",
        "training_session",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'in_progress'"),
    )
    op.create_table(
        "exercise_execution",
        sa.Column("session_id", sa.Uuid(), sa.ForeignKey("training_session.id"), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), primary_key=True),
        sa.Column("original_position", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("definition", sa.JSON(), nullable=False),
        sa.Column("resource_name", sa.Text()),
        sa.Column("resource_url", sa.Text()),
        sa.Column("resource_reference", sa.Text()),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("planned_minutes", sa.Integer(), nullable=False),
        sa.Column("active_ms", sa.BigInteger(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.Integer()),
        sa.CheckConstraint("status IN ('unfinished', 'completed', 'skipped')"),
        sa.CheckConstraint("planned_minutes BETWEEN 1 AND 1440 AND active_ms >= 0"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5"),
    )


def downgrade() -> None:
    op.drop_table("exercise_execution")
    op.drop_index("training_session_one_unfinished", table_name="training_session")
    op.drop_table("training_session")
